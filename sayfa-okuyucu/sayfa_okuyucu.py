"""Sayfa okuyucu: Claude için küçük bir uzak MCP sunucusu."""
import ipaddress
import os
import socket
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura
from fastmcp import FastMCP

GIZLI = os.environ.get("GIZLI", "")
if len(GIZLI) < 24:
    raise SystemExit("GIZLI en az 24 karakter olmalı.")

AZAMI_BAYT = 3_000_000
mcp = FastMCP("sayfa-okuyucu")


def adresi_denetle(url: str) -> None:
    """İç ağ ve yerel adreslere erişimi engeller."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("Yalnızca http/https adresleri okunur.")
    for bilgi in socket.getaddrinfo(p.hostname, None):
        if not ipaddress.ip_address(bilgi[4][0]).is_global:
            raise ValueError("Bu adrese erişime izin verilmiyor.")


def indir(url: str) -> str:
    basliklar = {"User-Agent": "SayfaOkuyucu/1.0"}
    with httpx.Client(timeout=20, headers=basliklar, trust_env=False) as istemci:
        for _ in range(5):  # her yönlendirme yeniden denetlenir
            adresi_denetle(url)
            with istemci.stream("GET", url) as yanit:
                if yanit.is_redirect:
                    url = urljoin(url, yanit.headers["location"])
                    continue
                yanit.raise_for_status()
                tur = yanit.headers.get("content-type", "")
                if not any(t in tur for t in ("text/", "html", "json", "xml")):
                    raise ValueError(f"Desteklenmeyen içerik türü: {tur}")
                veri = bytearray()
                for parca in yanit.iter_bytes():
                    veri += parca
                    if len(veri) > AZAMI_BAYT:
                        raise ValueError("Sayfa çok büyük.")
                return veri.decode(yanit.encoding or "utf-8", errors="replace")
    raise ValueError("Çok fazla yönlendirme.")


@mcp.tool
def sayfa_oku(url: str, baslangic: int = 0) -> str:
    """Herkese açık bir web sayfasının ana metnini döndürür.

    Uzun sayfalarda devamını okumak için 'baslangic' değerini artır.
    """
    ham = indir(url)
    metin = trafilatura.extract(ham, include_links=True) or ham
    parca = metin[baslangic:baslangic + 20_000]
    kalan = len(metin) - baslangic - len(parca)
    if kalan > 0:
        parca += f"\n\n[{kalan} karakter daha var; baslangic={baslangic + len(parca)}]"
    return parca


if __name__ == "__main__":
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 8000)),
        path=f"/mcp-{GIZLI}",
    )
