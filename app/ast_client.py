"""Client du service AST."""

from app.config import settings


class ASTServiceError(Exception):
    """Erreur renvoyée par le service AST."""


class ASTServiceClient:
    """Client HTTP du service AST."""

    def __init__(self, base_url: str | None = None, timeout: float = 10.0):
        self.base_url = (base_url or settings.ast_service_url).rstrip("/")
        self.timeout = timeout

    async def analyze(self, source_code: str) -> dict:
        """Envoie le code au service AST et renvoie son analyse."""
        import httpx

        url = f"{self.base_url}/analyze/text"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    url,
                    content=source_code.encode("utf-8"),
                    headers={"Content-Type": "text/plain"},
                )
        except httpx.HTTPError as exc:
            raise ASTServiceError(
                f"Impossible de joindre le service AST ({self.base_url}) : {exc}"
            ) from exc

        if response.status_code != 200:
            raise ASTServiceError(
                f"Le service AST a renvoyé une erreur ({response.status_code}) : {response.text}"
            )

        return response.json()

    async def health(self) -> bool:
        """Vérifie que le service AST répond."""
        import httpx

        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(f"{self.base_url}/health")
            return response.status_code == 200
        except httpx.HTTPError:
            return False
