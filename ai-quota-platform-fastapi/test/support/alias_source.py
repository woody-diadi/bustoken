"""Minimal public-model alias source for gateway boundary tests."""


class FakeAliasSource:
    """Match aliases without carrying any billing configuration."""

    # 定义函数 __init__，接收 self, aliases
    def __init__(self, *, aliases):
        # Keep explicit alias fixtures independent from enterprise prices.
        self.aliases = aliases

    # 定义异步函数 find_aliases，接收 self, normalized_alias, client_type, at
    async def find_aliases(self, normalized_alias, client_type, at):
        # Alias fixtures represent already published metadata; keep client-specific matching.
        return [
            row
            for row in self.aliases
            if row.normalized_alias == normalized_alias and row.client_type in (None, client_type)
        ]
