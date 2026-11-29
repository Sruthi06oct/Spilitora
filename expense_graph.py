"""Directed weighted graph representation of suggested member settlements."""


class ExpenseGraph:
    """Adjacency map for directed debtor-to-creditor settlement edges."""

    def __init__(self) -> None:
        self.adjacency: dict[int, dict[int, int]] = {}

    def add_edge(self, debtor: int, creditor: int, amount_paise: int) -> None:
        if debtor == creditor or amount_paise <= 0:
            raise ValueError("A debt edge needs distinct members and a positive amount.")
        self.adjacency.setdefault(debtor, {})[creditor] = (
            self.adjacency.setdefault(debtor, {}).get(creditor, 0) + amount_paise
        )
        self.adjacency.setdefault(creditor, {})

    def edges(self) -> list[tuple[int, int, int]]:
        return [(source, target, amount) for source, links in self.adjacency.items()
                for target, amount in links.items()]
