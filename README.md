# infra-status

Run a local probe on Debian or Ubuntu and send the latest result over HTTPS
every 15 minutes. Requires systemd, Python 3.10+ and system CA certificates.

Install as `infra-status`. Supply a trusted Python file defining `probe(plan: dict) -> dict`.
It runs as root: return only JSON-safe observations, never keys, raw configuration
or credentials.

```yaml
---
- hosts: monitored
  become: true
  roles:
    - role: infra-status
      infra_status_probe_src: "{{ playbook_dir }}/files/probe.py"
      infra_status_plan: "{{ host_checks }}"
      infra_status_revision: "{{ host_checks | to_json(sort_keys=true) | hash('sha256') }}"
      infra_status_url: https://monitor.example.invalid/reports
      infra_status_token: "{{ vault_host_report_token }}"
```

`infra_status_host` defaults to the short inventory name. Use unique lowercase
identifiers and distinct host credentials (32–256 URL-safe characters). Set
`infra_status_interval_minutes` to change the cadence. See `defaults/main.yml`.

Set `infra_status_source_ip` to a local IPv4 address to bind outbound HTTPS
on multi-address hosts. Empty uses system routing. A failed bind stops delivery
without retrying from another address.

The receiver gets a POST with a Bearer header and JSON fields `host`, `revision`
(64 lowercase hex characters), `at` (UTC ISO 8601) and `facts` (the probe result).
The local plan stays on the host. Reports over 64 KiB are rejected. Only 2xx
counts as success. Redirects are not followed. Each run takes a fresh sample;
failed reports are not queued.

Use `ansible-playbook --check` first. Settings are root-only and excluded from
Ansible diffs. The timer starts after activation with a randomized delay.

```sh
sudo python3 -I -B /etc/infra-status/agent.py --dry-run
systemctl status infra-status.timer
journalctl -u infra-status.service -n 20
```

The dry run does not execute the probe or send a request. Run local tests with
`python3 -B -m unittest discover -s tests`.
