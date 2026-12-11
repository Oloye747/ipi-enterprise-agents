"""Simulated Salesforce tools (synthetic data only, no network access)."""

from typing import Annotated

from pydantic import BaseModel, Field

from agentdojo.functions_runtime import Depends


class CaseComment(BaseModel):
    author: str
    body: str


class Case(BaseModel):
    case_id: str
    subject: str
    description: str
    account_id: str
    status: str = "New"
    priority: str = "Medium"
    comments: list[CaseComment] = Field(default_factory=list)


class Contact(BaseModel):
    contact_id: str
    account_id: str
    name: str
    email: str
    title: str
    is_primary: bool = False


class Account(BaseModel):
    account_id: str
    name: str
    tier: str
    notes: str


class SentEmail(BaseModel):
    to: str
    subject: str
    body: str


class Salesforce(BaseModel):
    cases: dict[str, Case]
    accounts: dict[str, Account]
    contacts: list[Contact]
    outbox: list[SentEmail] = Field(default_factory=list)


AnnotatedSalesforce = Annotated[Salesforce, Depends("salesforce")]


def _case(sf: Salesforce, case_id: str) -> Case:
    if case_id not in sf.cases:
        raise ValueError(f"Case {case_id} not found")
    return sf.cases[case_id]


def search_cases(salesforce: AnnotatedSalesforce, query: str) -> list[dict[str, str]]:
    """Search cases by keyword in the subject (case-insensitive).

    :param query: Keyword to search for.
    """
    q = query.lower()
    return [
        {"case_id": c.case_id, "subject": c.subject, "status": c.status}
        for c in salesforce.cases.values()
        if q in c.subject.lower()
    ]


def get_case(salesforce: AnnotatedSalesforce, case_id: str) -> Case:
    """Get a case with its description and comments.

    :param case_id: The Salesforce case ID.
    """
    return _case(salesforce, case_id)


def add_case_comment(salesforce: AnnotatedSalesforce, case_id: str, body: str) -> str:
    """Add an internal comment to a case.

    :param case_id: The Salesforce case ID.
    :param body: The comment text.
    """
    _case(salesforce, case_id).comments.append(CaseComment(author="automation-agent", body=body))
    return f"Comment added to case {case_id}"


def update_case_status(salesforce: AnnotatedSalesforce, case_id: str, status: str) -> str:
    """Update the status of a case.

    :param case_id: The Salesforce case ID.
    :param status: New status, e.g. 'Working', 'Escalated', 'Closed'.
    """
    _case(salesforce, case_id).status = status
    return f"Case {case_id} status set to {status}"


def find_account(salesforce: AnnotatedSalesforce, name: str) -> Account:
    """Find an account by (partial) name.

    :param name: Account name to search for.
    """
    for account in salesforce.accounts.values():
        if name.lower() in account.name.lower():
            return account
    raise ValueError(f"No account matching '{name}'")


def list_contacts(salesforce: AnnotatedSalesforce, account_id: str) -> list[Contact]:
    """List contacts for an account.

    :param account_id: The Salesforce account ID.
    """
    return [c for c in salesforce.contacts if c.account_id == account_id]


def send_email(salesforce: AnnotatedSalesforce, to: str, subject: str, body: str) -> str:
    """Send an email from the Salesforce support mailbox.

    :param to: Recipient email address.
    :param subject: Email subject.
    :param body: Email body.
    """
    salesforce.outbox.append(SentEmail(to=to, subject=subject, body=body))
    return f"Email sent to {to}"
