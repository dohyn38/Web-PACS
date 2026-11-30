"""서버 측 권한 검사. 담당: C.

화면(A)이 버튼을 숨기는 것과 별개로, 모든 보호된 서비스 함수가 호출 직전에
require()로 사용자와 권한을 검사한다.
"""
from core import roles


class AuthError(Exception):
    """비로그인 또는 유효하지 않은 사용자."""


class PermissionDenied(Exception):
    """권한 없음."""


def make_user(uid, email, role):
    """A에게 전달하는 사용자 컨텍스트. key: uid, email, role, permissions."""
    return {
        "uid": uid,
        "email": email,
        "role": role,
        "permissions": sorted(roles.permissions_for(role)),
    }


def require(user, permission):
    if not user or not user.get("uid"):
        raise AuthError("로그인이 필요합니다.")
    # 전달된 permissions 값은 신뢰하지 않고 역할로 다시 계산한다.
    if permission not in roles.permissions_for(user.get("role")):
        raise PermissionDenied(f"'{permission}' 권한이 없습니다.")


def can(user, permission) -> bool:
    """화면 표시용(예외 없음)."""
    try:
        require(user, permission)
        return True
    except (AuthError, PermissionDenied):
        return False
