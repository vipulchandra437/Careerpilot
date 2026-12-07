import os
from pathlib import Path

REQUIRED = [
    'DATABASE_URL',
    'JWT_SECRET_KEY',
    'OPENROUTER_API_KEY',
]
PROD_REQUIRED = [
    'GITHUB_TOKEN_ENCRYPTION_KEY',
    'S3_ENDPOINT_URL',
    'S3_ACCESS_KEY',
    'S3_SECRET_KEY',
    'JUDGE0_BASE_URL',
]
PLACEHOLDERS = {
    'JWT_SECRET_KEY': {'replace-with-a-random-secret'},
    'GITHUB_TOKEN_ENCRYPTION_KEY': {'replace-with-a-random-long-key', ''},
    'OPENROUTER_API_KEY': {'sk-or-replace-with-your-key', ''},
}

def load_env(path):
    if not Path(path).exists():
        return
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        os.environ.setdefault(k.strip(), v.strip())

def main():
    load_env('.env')
    env = os.getenv('ENVIRONMENT', 'development').lower()
    vercel_prod = os.getenv('VERCEL_ENV') == 'production'
    deployed = env == 'production' or vercel_prod
    missing = []
    for k in REQUIRED:
        v = os.getenv(k, '')
        if not v or v in PLACEHOLDERS.get(k, set()):
            missing.append(k)
    if deployed:
        for k in PROD_REQUIRED:
            v = os.getenv(k, '')
            if not v or v in PLACEHOLDERS.get(k, set()):
                missing.append(k)
    if missing:
        print('Missing/placeholder env vars:')
        for k in missing:
            print(f' - {k}')
        raise SystemExit(1)
    print('env check ok')

if __name__ == '__main__':
    main()
