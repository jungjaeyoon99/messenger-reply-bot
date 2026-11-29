# Cloudflare Tunnel

공기계의 로컬 API(`127.0.0.1:8000`)를 HTTPS 주소로 노출합니다.

```bash
pkg install -y cloudflared

# 빠른 임시 터널 (테스트용, 주소가 매번 바뀜)
cloudflared tunnel --url http://127.0.0.1:8000
```

운영에서는 named tunnel 을 권장합니다.

```bash
cloudflared tunnel login
cloudflared tunnel create class-api
cloudflared tunnel route dns class-api api.jjy0205.site
cat > ~/.cloudflared/config.yml <<'YAML'
tunnel: class-api
credentials-file: /data/data/com.termux/files/home/.cloudflared/<tunnel-id>.json
ingress:
  - hostname: api.jjy0205.site
    service: http://127.0.0.1:8000
  - service: http_status:404
YAML
cloudflared tunnel run class-api
```

## 노출 시 주의

- `HOST=127.0.0.1` 유지 → 터널만 접근 가능.
- `CORS_ORIGINS` 는 실제 사이트 도메인만.
- `/api/commands/execute`, `/api/internal/*` 는 `X-API-Key` 없이는 401.
- Cloudflare Access 를 붙여 관리자 경로를 추가 보호할 수 있습니다(선택).
- 터널 주소가 바뀌면 `web/assets/js/config.js` 의 `apiBase` 도 함께 바꿉니다.
