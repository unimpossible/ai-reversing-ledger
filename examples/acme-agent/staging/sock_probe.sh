#!/bin/bash
# evidence-for: C-L001
# run as: nobody-user on example VM, acmed 2.4.1
# success looks like: "loglevel=debug" appears in /var/log/acme/acmed.log
printf '\x07debug' | socat - UNIX-CONNECT:/run/acme/acme.sock
