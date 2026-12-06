"""角色标识解析。

权限来源是请求头 `user-role`，支持逗号分隔的多个角色，例如 `reader,writer`。
多角色时各角色的权限取**并集**——即拥有其中任意一个角色的全部权限。

角色名大小写敏感，未知角色按无权限处理（最小权限原则）。
"""


from collections.abc import Iterable

# 请求头中角色之间的分隔符
ROLE_SEPARATOR = ","


def parse_roles(role: str | Iterable[str] | None) -> tuple[str, ...]:
    """把角色标识解析为角色名元组。

    Args:
        role: 角色标识。可以是单个角色字符串（其中可含逗号分隔的多个角色），
            也可以是角色字符串/角色集合的可迭代对象。None 表示无角色。

    Returns:
        角色名元组。已去除空白项与重复项，保留首次出现顺序。
    """

    if role is None:
        return ()

    if isinstance(role, str):
        candidates: list[str] = [role]
    else:
        candidates = []
        for item in role:
            candidates.append(item)

    roles: list[str] = []
    for candidate in candidates:
        for name in candidate.split(ROLE_SEPARATOR):
            name = name.strip()
            if name and name not in roles:
                roles.append(name)

    return tuple(roles)
