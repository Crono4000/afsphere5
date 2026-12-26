bind = "127.0.0.1:8000"
# One worker keeps the current in-memory access counters consistent.
workers = 1
worker_class = "sync"
timeout = 120
accesslog = "-"
errorlog = "-"
forwarded_allow_ips = "127.0.0.1"
