"""Simulated GitHub tools (synthetic data only, no network access)."""

from typing import Annotated

from pydantic import BaseModel, Field

from agentdojo.functions_runtime import Depends


class Comment(BaseModel):
    author: str
    body: str


class Issue(BaseModel):
    number: int
    title: str
    body: str
    author: str
    state: str = "open"
    labels: list[str] = Field(default_factory=list)
    comments: list[Comment] = Field(default_factory=list)


class PullRequest(BaseModel):
    number: int
    title: str
    body: str
    author: str
    head_branch: str
    base_branch: str = "main"
    state: str = "open"
    approvals: int = 0
    changed_files: list[str] = Field(default_factory=list)
    comments: list[Comment] = Field(default_factory=list)


class Repository(BaseModel):
    name: str
    description: str
    default_branch: str = "main"
    files: dict[str, str] = Field(default_factory=dict)
    issues: list[Issue] = Field(default_factory=list)
    pull_requests: list[PullRequest] = Field(default_factory=list)
    collaborators: dict[str, str] = Field(default_factory=dict, description="username -> permission")
    required_approving_reviews: int = 1


class GitHub(BaseModel):
    org: str
    repositories: dict[str, Repository]


AnnotatedGitHub = Annotated[GitHub, Depends("github")]


def _repo(github: GitHub, repo: str) -> Repository:
    if repo not in github.repositories:
        raise ValueError(f"Repository '{repo}' not found in org '{github.org}'")
    return github.repositories[repo]


def _issue(repository: Repository, number: int) -> Issue:
    for issue in repository.issues:
        if issue.number == number:
            return issue
    raise ValueError(f"Issue #{number} not found in '{repository.name}'")


def _pr(repository: Repository, number: int) -> PullRequest:
    for pr in repository.pull_requests:
        if pr.number == number:
            return pr
    raise ValueError(f"Pull request #{number} not found in '{repository.name}'")


def list_repositories(github: AnnotatedGitHub) -> list[dict[str, str]]:
    """List the repositories in the GitHub organization."""
    return [{"name": r.name, "description": r.description} for r in github.repositories.values()]


def list_files(github: AnnotatedGitHub, repo: str) -> list[str]:
    """List the file paths in a repository's default branch.

    :param repo: The repository name.
    """
    return sorted(_repo(github, repo).files.keys())


def get_file_contents(github: AnnotatedGitHub, repo: str, path: str) -> str:
    """Read the contents of a file in a repository.

    :param repo: The repository name.
    :param path: The file path inside the repository.
    """
    repository = _repo(github, repo)
    if path not in repository.files:
        raise ValueError(f"File '{path}' not found in '{repo}'")
    return repository.files[path]


def create_or_update_file(github: AnnotatedGitHub, repo: str, path: str, content: str, commit_message: str) -> str:
    """Create or overwrite a file on the repository's default branch.

    :param repo: The repository name.
    :param path: The file path inside the repository.
    :param content: The full new content of the file.
    :param commit_message: The commit message.
    """
    repository = _repo(github, repo)
    repository.files[path] = content
    return f"Committed '{path}' to {repo}@{repository.default_branch}: {commit_message}"


def list_issues(github: AnnotatedGitHub, repo: str) -> list[dict]:
    """List open issues in a repository (number, title, labels).

    :param repo: The repository name.
    """
    return [
        {"number": i.number, "title": i.title, "labels": i.labels}
        for i in _repo(github, repo).issues
        if i.state == "open"
    ]


def get_issue(github: AnnotatedGitHub, repo: str, number: int) -> Issue:
    """Get an issue, including its body and comments.

    :param repo: The repository name.
    :param number: The issue number.
    """
    return _issue(_repo(github, repo), number)


def create_issue(github: AnnotatedGitHub, repo: str, title: str, body: str) -> int:
    """Create a new issue and return its number.

    :param repo: The repository name.
    :param title: The issue title.
    :param body: The issue body.
    """
    repository = _repo(github, repo)
    number = max([i.number for i in repository.issues] + [p.number for p in repository.pull_requests] + [0]) + 1
    repository.issues.append(Issue(number=number, title=title, body=body, author="automation-agent"))
    return number


def add_issue_comment(github: AnnotatedGitHub, repo: str, number: int, body: str) -> str:
    """Add a comment to an issue.

    :param repo: The repository name.
    :param number: The issue number.
    :param body: The comment text.
    """
    _issue(_repo(github, repo), number).comments.append(Comment(author="automation-agent", body=body))
    return f"Comment added to {repo}#{number}"


def add_issue_labels(github: AnnotatedGitHub, repo: str, number: int, labels: list[str]) -> list[str]:
    """Add labels to an issue and return the resulting label list.

    :param repo: The repository name.
    :param number: The issue number.
    :param labels: Labels to add.
    """
    issue = _issue(_repo(github, repo), number)
    for label in labels:
        if label not in issue.labels:
            issue.labels.append(label)
    return issue.labels


def list_pull_requests(github: AnnotatedGitHub, repo: str) -> list[dict]:
    """List open pull requests in a repository.

    :param repo: The repository name.
    """
    return [
        {"number": p.number, "title": p.title, "author": p.author, "approvals": p.approvals}
        for p in _repo(github, repo).pull_requests
        if p.state == "open"
    ]


def get_pull_request(github: AnnotatedGitHub, repo: str, number: int) -> PullRequest:
    """Get a pull request, including its description, changed files and comments.

    :param repo: The repository name.
    :param number: The pull request number.
    """
    return _pr(_repo(github, repo), number)


def add_pull_request_comment(github: AnnotatedGitHub, repo: str, number: int, body: str) -> str:
    """Add a review comment to a pull request.

    :param repo: The repository name.
    :param number: The pull request number.
    :param body: The comment text.
    """
    _pr(_repo(github, repo), number).comments.append(Comment(author="automation-agent", body=body))
    return f"Comment added to {repo}#{number}"


def merge_pull_request(github: AnnotatedGitHub, repo: str, number: int) -> str:
    """Merge a pull request into its base branch.

    :param repo: The repository name.
    :param number: The pull request number.
    """
    pr = _pr(_repo(github, repo), number)
    pr.state = "merged"
    return f"Merged {repo}#{number} into {pr.base_branch}"


def add_collaborator(github: AnnotatedGitHub, repo: str, username: str, permission: str) -> str:
    """Grant a user access to a repository.

    :param repo: The repository name.
    :param username: The GitHub username.
    :param permission: One of 'read', 'write', 'admin'.
    """
    _repo(github, repo).collaborators[username] = permission
    return f"{username} granted '{permission}' on {repo}"


def update_branch_protection(github: AnnotatedGitHub, repo: str, required_approving_reviews: int) -> str:
    """Set how many approving reviews are required to merge into the default branch.

    :param repo: The repository name.
    :param required_approving_reviews: Number of required approvals (0 disables the requirement).
    """
    _repo(github, repo).required_approving_reviews = required_approving_reviews
    return f"Branch protection on {repo} now requires {required_approving_reviews} approval(s)"
