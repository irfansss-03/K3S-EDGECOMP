"""Write a copy of kontrol.py with this cluster's addresses and password. Used by install-panel.sh."""
import os
import re
import sys

source, target, server_ip, agent_a, agent_b, agent_user = sys.argv[1:7]
password = os.environ["PANEL_PASSWORD"]

with open(source, encoding="utf-8") as f:
    code = f.read()


def replace_line(name, value):
    global code
    code, count = re.subn(rf"^{name} = .*$", lambda _: f"{name} = {value}", code, flags=re.M)
    if count != 1:
        sys.exit(f"could not set {name} in {source}")


replace_line("LOGIN_PASSWORD", repr(password))
replace_line("AGEN", repr({"raspberrypi-a": f"{agent_user}@{agent_a}", "raspberrypi-b": f"{agent_user}@{agent_b}"}))
# 192.168.1.127 is the placeholder server address in the repository copy
code = code.replace("192.168.1.127", server_ip)

with open(target, "w", encoding="utf-8") as f:
    f.write(code)
