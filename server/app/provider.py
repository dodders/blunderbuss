class ProviderError(Exception):
    """A failure talking to an import provider (Lichess, Chess.com); the message is user-facing."""
