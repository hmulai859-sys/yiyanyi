import pytest

from src.config import secrets


class FakeKeyringBackend:
    priority = 1

    def __init__(self):
        self.values = {}

    def get_password(self, service, account):
        return self.values.get((service, account))

    def set_password(self, service, account, value):
        self.values[service, account] = value

    def delete_password(self, service, account):
        del self.values[service, account]


@pytest.fixture(autouse=True)
def fake_keyring_backend(monkeypatch):
    # 旧测试和后续 UI 测试即便直接构造 JsonConfigStore，也不会访问真实凭据库。
    backend = FakeKeyringBackend()
    monkeypatch.setattr(secrets, "_native_backend", lambda: backend)
    return backend
