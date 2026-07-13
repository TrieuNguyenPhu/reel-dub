"""Fake AWS client error helper for contract tests."""

from __future__ import annotations


class FakeClientError(Exception):
    def __init__(self, code: str, message: str = "error") -> None:
        super().__init__(message)
        self.response = {"Error": {"Code": code, "Message": message}}
