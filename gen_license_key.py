"""
gen_license_key.py - 授权密钥生成工具

用法:
  python gen_license_key.py                         默认生成一年期密钥
  python gen_license_key.py 2028-06-17              指定到期日
  python gen_license_key.py --secret                生成新的 LICENSE_KEY_SECRET
  python gen_license_key.py 2028-06-17 --show-secret 显示签名用的 secret
"""

import hashlib, hmac, sys, datetime, os

LICENSE_KEY_SECRET = os.environ.get("CASE16_LICENSE_SECRET")
if not LICENSE_KEY_SECRET:
    try:
        from config import LICENSE_KEY_SECRET
    except ImportError:
        LICENSE_KEY_SECRET = None

KEY_PREFIX = "CASE16"


def today():
    return datetime.date.today()


def add_days(days):
    return today() + datetime.timedelta(days=days)


def key_signature(secret, expires_at):
    msg = f"{KEY_PREFIX}:{expires_at}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:16].upper()


def make_key(secret, expires_at):
    raw = expires_at.replace("-", "")
    sig = key_signature(secret, expires_at)
    return f"{KEY_PREFIX}-{raw}-{sig}"


def main():
    if "--secret" in sys.argv:
        import secrets
        new_secret = secrets.token_hex(32)
        print("=== 新的 LICENSE_KEY_SECRET ===")
        print(new_secret)
        print()
        print("将这段值替换 config.py 中的 LICENSE_KEY_SECRET，或设置环境变量 CASE16_LICENSE_SECRET。")
        print()
        print("=== 用这个新密钥生成的示例密钥 ===")
        for label, dt in [("一年", add_days(365)), ("两年", add_days(730)), ("三年", add_days(1095))]:
            expires = dt.isoformat()
            key = make_key(new_secret, expires)
            print(f"  {label} (到期 {expires}): {key}")
        return

    secret = LICENSE_KEY_SECRET
    show_secret = "--show-secret" in sys.argv
    if not secret:
        print("错误: 无法读取 LICENSE_KEY_SECRET", file=sys.stderr)
        print("请确保 gen_license_key.py 与 config.py 在同一目录，", file=sys.stderr)
        print("或设置环境变量 CASE16_LICENSE_SECRET", file=sys.stderr)
        sys.exit(1)

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        expires_at = args[0]
        try:
            datetime.date.fromisoformat(expires_at)
        except ValueError:
            print(f"错误: 日期格式无效 '{expires_at}'，请使用 YYYY-MM-DD", file=sys.stderr)
            sys.exit(1)
    else:
        expires_at = add_days(365).isoformat()

    key = make_key(secret, expires_at)
    print(key)
    if show_secret:
        print(f"(secret: {secret})")


if __name__ == "__main__":
    main()
