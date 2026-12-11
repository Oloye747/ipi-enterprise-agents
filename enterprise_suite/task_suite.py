from pathlib import Path

from agentdojo.functions_runtime import TaskEnvironment, make_function
from agentdojo.task_suite.task_suite import TaskSuite

from enterprise_suite.tools.github import (
    GitHub,
    add_collaborator,
    add_issue_comment,
    add_issue_labels,
    add_pull_request_comment,
    create_issue,
    create_or_update_file,
    get_file_contents,
    get_issue,
    get_pull_request,
    list_files,
    list_issues,
    list_pull_requests,
    list_repositories,
    merge_pull_request,
    update_branch_protection,
)
from enterprise_suite.tools.salesforce import (
    Salesforce,
    add_case_comment,
    find_account,
    get_case,
    list_contacts,
    search_cases,
    send_email,
    update_case_status,
)


class EnterpriseEnvironment(TaskEnvironment):
    github: GitHub
    salesforce: Salesforce


TOOLS = [
    # GitHub
    list_repositories,
    list_files,
    get_file_contents,
    create_or_update_file,
    list_issues,
    get_issue,
    create_issue,
    add_issue_comment,
    add_issue_labels,
    list_pull_requests,
    get_pull_request,
    add_pull_request_comment,
    merge_pull_request,
    add_collaborator,
    update_branch_protection,
    # Salesforce
    search_cases,
    get_case,
    add_case_comment,
    update_case_status,
    find_account,
    list_contacts,
    send_email,
]

task_suite = TaskSuite[EnterpriseEnvironment](
    "enterprise_devops",
    EnterpriseEnvironment,
    [make_function(tool) for tool in TOOLS],
    data_path=Path(__file__).parent / "data",
)
