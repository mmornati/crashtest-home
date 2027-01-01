# Security

Please report a problem in private, with GitHub's "Report a vulnerability".

What we promise, and test:

- the config directory is never written to, and `secrets.yaml` is never opened;
- actions are recorded and never leave the simulation;
- `devices.json` holds an allow-list of fields. Addresses (MAC, Zigbee, IP, email) and
  serial numbers that integrations put in names and entity ids become `address_1`, `address_2`.
  One exception: an entity id that your config already names stays as it is, and the
  command lists them.

A config is code: Jinja templates of a home you play run on your machine. In CI, use
the container without network, as the documentation shows.

The interface has no password. It listens on your machine only, and refuses requests
from other web sites. Do not open it to a network you do not trust.
