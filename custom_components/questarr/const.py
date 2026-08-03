"""Constants for the Questarr integration."""

DOMAIN = "questarr"

CONF_URL = "url"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_VERIFY_SSL = "verify_ssl"
CONF_DEBUG_LOGGING = "debug_logging"

DEFAULT_VERIFY_SSL = True
DEFAULT_DEBUG_LOGGING = False

# Questarr's own authRateLimiter allows 20 req / 15 min on /api/auth/login.
# After a confirmed bad-credentials failure we back off for this long before
# trying again, so a burst of proxied card requests during an outage doesn't
# hammer that limiter.
LOGIN_FAIL_COOLDOWN = 30

# Re-issue the cached JWT once fewer than this many seconds remain before its
# `exp` claim — avoids racing a request against expiry.
TOKEN_REISSUE_MARGIN = 60

REQUEST_TIMEOUT = 8
