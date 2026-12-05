"""Fictional seed data shared by the stub backend and the login fixtures.

Every account, site and member below is invented for testing. There is no real
person, company, member record or customer name anywhere in this repository.
"""

from __future__ import annotations

from dataclasses import dataclass

ORG_ID = "org-demo-member-space"


@dataclass(frozen=True)
class AccountSeed:
    id: str
    username: str
    role: str
    display_name: str
    site_id: str
    scopes: tuple[str, ...]


@dataclass(frozen=True)
class MiniMemberSeed:
    id: str
    code: str
    display_name: str
    org_id: str
    certified: bool
    verified_at: str | None


ACCOUNT_SEEDS: tuple[AccountSeed, ...] = (
    AccountSeed("acct-sales-a", "sales.rep.a", "sales_rep_a", "招商顾问 A", "site-north", ("crm:read", "crm:write", "me:read")),
    AccountSeed("acct-sales-b", "sales.rep.b", "sales_rep_b", "招商顾问 B", "site-south", ("crm:read", "crm:write", "me:read")),
    AccountSeed("acct-ops-lead", "ops.lead", "ops_lead", "运营主管", "site-hq", ("ops:read", "ops:write", "me:read")),
    AccountSeed("acct-site-head", "site.head", "site_head", "会所负责人", "site-east", ("site:read", "site:write", "me:read")),
    AccountSeed("acct-member-manager", "member.manager", "member_manager", "会员经理", "site-west", ("member:read", "member:write", "me:read")),
    AccountSeed("acct-front-desk", "front.desk", "front_desk", "前台", "site-west", ("member:read", "visit:write", "me:read")),
    AccountSeed("acct-finance", "finance", "finance", "财务", "site-hq", ("billing:read", "billing:write", "me:read")),
    AccountSeed("acct-admin", "admin", "admin", "平台管理员", "site-hq", ("admin:directory", "me:read")),
)

MINI_MEMBER_SEEDS: tuple[MiniMemberSeed, ...] = (
    MiniMemberSeed("member-1001", "mini-code-certified", "会员企业联系人 甲", ORG_ID, True, "2026-10-02T09:15:00Z"),
    MiniMemberSeed("member-1002", "mini-code-unverified", "会员企业联系人 乙", ORG_ID, False, None),
)


def account_seed(role: str) -> AccountSeed:
    for item in ACCOUNT_SEEDS:
        if item.role == role:
            return item
    raise KeyError("unknown role: " + role)


def mini_seed(certified: bool) -> MiniMemberSeed:
    for item in MINI_MEMBER_SEEDS:
        if item.certified is certified:
            return item
    raise KeyError("no mini member seed for certified=" + str(certified))
