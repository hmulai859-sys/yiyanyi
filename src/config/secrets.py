"""API Key 只交给系统凭据库；不可用时不退回到文件。"""
from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from keyring.backend import KeyringBackend

SERVICE = "ScreenTranslator"
UNAVAILABLE = "系统凭据库不可用或已锁定，无法安全保存 API Key。"


class SecretStoreError(RuntimeError):
    """可向用户展示；不转述第三方后端可能携带密钥的错误。"""


class SecretStore(Protocol):
    def get(self, account: str) -> str | None: ...
    def set(self, account: str, value: str) -> None: ...
    def delete(self, account: str) -> None: ...


class NullSecretStore:
    """拒绝读写；调用方能区分“不可用”和“没有保存”。"""

    def get(self, account: str) -> str | None:
        raise SecretStoreError(UNAVAILABLE)

    def set(self, account: str, value: str) -> None:
        raise SecretStoreError(UNAVAILABLE)

    def delete(self, account: str) -> None:
        raise SecretStoreError(UNAVAILABLE)


def _native_backend() -> KeyringBackend:
    # 不使用 ChainerBackend：第三方插件可能回退到明文文件。
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring as Backend
    elif sys.platform == "darwin":
        from keyring.backends.macOS import Keyring as Backend
    elif sys.platform.startswith("linux"):
        from keyring.backends.SecretService import Keyring as Backend
    else:
        raise SecretStoreError(UNAVAILABLE)
    return Backend()


class KeyringSecretStore:
    def __init__(self, backend: KeyringBackend) -> None:
        self._backend = backend

    @staticmethod
    def _check_account(account: str) -> None:
        # WinVault 将空用户名当成通配，不能用它查询某个 provider。
        if not account.strip():
            raise SecretStoreError("翻译提供商不能为空。")

    def get(self, account: str) -> str | None:
        self._check_account(account)
        try:
            return self._backend.get_password(SERVICE, account)
        except Exception:
            raise SecretStoreError(UNAVAILABLE) from None

    def set(self, account: str, value: str) -> None:
        self._check_account(account)
        try:
            self._backend.set_password(SERVICE, account, value)
        except Exception:
            raise SecretStoreError(UNAVAILABLE) from None

    def delete(self, account: str) -> None:
        if self.get(account) is None:
            return
        try:
            self._backend.delete_password(SERVICE, account)
        except Exception:
            raise SecretStoreError(UNAVAILABLE) from None


def create_secret_store() -> SecretStore:
    """检查原生后端依赖/服务就绪，并只读探测；不创建临时凭据。"""
    try:
        backend = _native_backend()
        if backend.priority > 0:
            backend.get_password(f"{SERVICE}.probe", "availability")
            return KeyringSecretStore(backend)
    except Exception:
        # 包缺失、无桌面会话、用户拒绝解锁均不应阻止程序启动。
        pass
    return NullSecretStore()
