# auth.py
# Basit demo kimlik doğrulama (DB YOK)
# Ortam değişkenleriyle (ENV) yapılandırılabilir.

import os

# Varsayılan demo kullanıcıları:
# - admin / admin123
# - demo  / demo123
_DEFAULT_USERS = {
    "admin": "admin123",
    "demo": "demo123",
}

def _load_users_from_env():
    """
    USERS env değişkeni ile basit sözlük tanımı yapabilirsin:
      USERS='admin:MyPass;analist:Secret123'
    Yoksa default kullanıcılar kullanılır.
    """
    raw = os.getenv("USERS", "").strip()
    if not raw:
        return _DEFAULT_USERS.copy()
    users = {}
    for pair in raw.split(";"):
        if not pair.strip():
            continue
        if ":" not in pair:
            continue
        u, p = pair.split(":", 1)
        users[u.strip()] = p.strip()
    return users

USERS = _load_users_from_env()

def check_credentials(username: str, password: str) -> bool:
    if not username or not password:
        return False
    u = str(username).strip()
    p = str(password).strip()
    expected = USERS.get(u)
    return expected is not None and expected == p
