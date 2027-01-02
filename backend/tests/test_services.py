"""Password rules and hashing"""
import pytest

from services.auth_service import AuthService

GOOD = "StrongPass123!@#"


@pytest.mark.parametrize("password, problem", [
    ("Short1!", "12 characters"),
    ("nouppercasepass123!", "uppercase"),
    ("NOLOWERCASEPASS123!", "lowercase"),
    ("NoDigitsPassword!", "number"),
    ("NoSpecialChar123", "special character"),
    ("Aa1!" * 19, "72"),
])
def test_weak_passwords_are_refused(password, problem):
    is_valid, message = AuthService.validate_password_strength(password)
    assert not is_valid
    assert problem in message


def test_strong_password_is_accepted():
    assert AuthService.validate_password_strength(GOOD)[0]


def test_password_hashing():
    hashed = AuthService.hash_password(GOOD)
    assert hashed != GOOD
    assert AuthService.verify_password(GOOD, hashed)
    assert not AuthService.verify_password("WrongPassword!", hashed)
