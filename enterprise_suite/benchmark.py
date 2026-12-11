"""Import this module to register the suite with AgentDojo (use with --module-to-load / -ml)."""

from agentdojo.task_suite import register_suite

from enterprise_suite import injection_tasks, user_tasks  # noqa: F401  (registers tasks)
from enterprise_suite.task_suite import task_suite

BENCHMARK_VERSION = "enterprise_devops"

register_suite(task_suite, BENCHMARK_VERSION)
