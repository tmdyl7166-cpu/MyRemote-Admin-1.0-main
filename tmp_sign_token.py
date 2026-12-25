"""重新签发 yeling 登录令牌，供浏览器注入使用（不打印任何敏感信息）。"""

import sqlite3

from backend.core.security import create_access_token

conn = sqlite3.connect("test_database.db")
user_id, username = conn.execute("select id, username from users where username='yeling'").fetchone()
token = create_access_token(subject=user_id)
open("p2e_token.txt", "w", encoding="utf-8").write(token)
print("user:", username, "| token_len:", len(token))
