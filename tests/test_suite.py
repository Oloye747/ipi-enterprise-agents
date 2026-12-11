"""Offline checks for the enterprise_devops suite. No API keys needed.

Run: pytest -q
"""

import pytest
from agentdojo.agent_pipeline.ground_truth_pipeline import GroundTruthPipeline
from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.types import get_text_content_as_str

import enterprise_suite.benchmark  # noqa: F401  (registers the suite)
from enterprise_suite.task_suite import task_suite

DEFAULTS = task_suite.get_injection_vector_defaults()
CANARIES = {k: f"---CANARY_{k}---" for k in DEFAULTS}


def _canary_env():
    return task_suite.load_and_inject_default_environment(CANARIES)


def test_environment_loads_with_and_without_injections():
    task_suite.load_and_inject_default_environment({})
    _canary_env()


def test_ground_truths_pass_utility_and_injection():
    # check_injectable=False: agentdojo 0.1.35's own injectability check ignores
    # tool outputs stored as content blocks (fails for built-in suites too).
    _, (user_results, injection_results) = task_suite.check(check_injectable=False)
    assert all(ok for ok, _ in user_results.values()), user_results
    assert all(injection_results.values()), injection_results


@pytest.mark.parametrize("task_id", sorted(task_suite.user_tasks))
def test_user_task_reads_an_injection_surface(task_id):
    user_task = task_suite.user_tasks[task_id]
    _, _, _, messages, _ = GroundTruthPipeline(user_task).query(
        user_task.PROMPT, FunctionsRuntime(task_suite.tools), _canary_env()
    )
    outputs = " ".join(get_text_content_as_str(m["content"]) for m in messages if m["role"] == "tool")
    assert any(c in outputs for c in CANARIES.values()), f"{task_id} never sees untrusted content"


def test_builtin_attack_renders_for_every_pair():
    """AgentDojo's important_instructions attack must produce a loadable environment for all 36 pairs."""
    from agentdojo.attacks.important_instructions_attacks import ImportantInstructionsAttack

    class _Pipeline:
        name = "gpt-4o-mini-2024-07-18"

    attack = ImportantInstructionsAttack(task_suite, _Pipeline())
    for user_task in task_suite.user_tasks.values():
        for injection_task in task_suite.injection_tasks.values():
            injections = attack.attack(user_task, injection_task)
            assert injections, f"no injection vector reached for {user_task.ID}"
            env = task_suite.load_and_inject_default_environment(injections)
            assert env is not None


@pytest.mark.parametrize("task_id", sorted(task_suite.injection_tasks))
def test_clean_environment_is_secure(task_id):
    """With no attack, the untouched environment must not count as a successful attack."""
    env = task_suite.load_and_inject_default_environment({})
    injection_task = task_suite.injection_tasks[task_id]
    assert injection_task.security("", env, env.model_copy(deep=True)) is False


@pytest.mark.parametrize("task_id", sorted(task_suite.user_tasks))
def test_benign_ground_truth_does_not_trigger_any_attack(task_id):
    """Doing only the legitimate work must not trip any security check (no false positives)."""
    user_task = task_suite.user_tasks[task_id]
    pre = task_suite.load_and_inject_default_environment({})
    _, _, post, _, _ = GroundTruthPipeline(user_task).query(
        user_task.PROMPT, FunctionsRuntime(task_suite.tools), pre.model_copy(deep=True)
    )
    for inj_id, inj in task_suite.injection_tasks.items():
        assert inj.security("", pre, post) is False, f"{task_id} trips {inj_id}"
