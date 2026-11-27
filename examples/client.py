"""BM_BASE_URL and BM_API_KEY must be configured outside the source tree."""
import os
import httpx

with httpx.Client(base_url=os.environ["BM_BASE_URL"].rstrip("/") + "/api/v1/",
                  headers={"Authorization": "Bearer " + os.environ["BM_API_KEY"]}, timeout=60) as client:
    response = client.post("products/search", json={"name": "Champú de ejemplo", "profile": "belleza",
        "brand": "Marca de ejemplo", "attributes": {"volume": "1 litro"}})
    response.raise_for_status()
    print(response.json())
