#!/bin/sh
set -eu

# Ontop 5.5.0 exposes no bind-address CLI option and listens on wildcard.
# Keep the pre-production endpoint loopback-only with an idempotent host rule.
if ! iptables -C INPUT -p tcp --dport 18730 ! -i lo -j REJECT 2>/dev/null; then
  iptables -I INPUT 1 -p tcp --dport 18730 ! -i lo -j REJECT
fi

if command -v ip6tables >/dev/null 2>&1; then
  if ! ip6tables -C INPUT -p tcp --dport 18730 ! -i lo -j REJECT 2>/dev/null; then
    ip6tables -I INPUT 1 -p tcp --dport 18730 ! -i lo -j REJECT
  fi
fi
