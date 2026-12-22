# acmed control socket (fictional example)
Records: V-L001, V-L002, S-L001

Static RE of acmed-1a2b3c shows the accept loop never checks peer credentials. Command 0x07 (SET_LOGLEVEL)
is handled for any connected client. Only 0x01–0x09 are in the switch; the default case logs and drops.
