"""Balance computation from integer-paise contributions and shares."""


def calculate_balances(member_ids: list[int], contributions: dict[int, int],
                       shares: dict[int, int]) -> dict[int, int]:
    """Return net balance (paid minus owed) for each member.

    Time: O(n); space: O(n).
    """
    members = set(member_ids)
    if not members:
        return {}
    if not set(contributions).issubset(members) or not set(shares).issubset(members):
        raise ValueError("Contributions and shares must belong to group members.")
    if any(not isinstance(value, int) or value < 0 for value in (*contributions.values(), *shares.values())):
        raise ValueError("Contributions and shares must be non-negative integer paise.")
    result = {member: contributions.get(member, 0) - shares.get(member, 0) for member in members}
    if sum(result.values()) != 0:
        raise ValueError("Contributions and shares must represent the same total.")
    return result
