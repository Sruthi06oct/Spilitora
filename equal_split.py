"""Equal split with deterministic remainder distribution."""


def equal_split(total_paise: int, member_ids: list[int]) -> dict[int, int]:
    """Split total paise equally; earlier member IDs receive remainder paise.

    Time: O(n log n) for deterministic ordering; space: O(n).
    """
    if not isinstance(total_paise, int) or total_paise < 0:
        raise ValueError("Total must be a non-negative integer number of paise.")
    members = sorted(set(member_ids))
    if not members:
        raise ValueError("At least one participant is required.")
    if any(not isinstance(member, int) for member in members):
        raise ValueError("Member IDs must be integers.")
    quotient, remainder = divmod(total_paise, len(members))
    return {member: quotient + (index < remainder) for index, member in enumerate(members)}
