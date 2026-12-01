from supabase import Client


class DatabaseManager:
    """Holds the server-side client shared by the repositories."""

    def __init__(self, client: Client) -> None:
        self._client = client

    def get_client(self) -> Client:
        return self._client
