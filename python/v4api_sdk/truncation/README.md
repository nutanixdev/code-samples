# Nutanix v4 Python SDK - v4 API Response Truncation Demo

Script that lists up to 100 VMs from a Prism Central instance and displays response truncation info.

The Nutanix v4 APIs truncates responses based on a number of factors, each of which can contribute to the overall size of the response.

For example, these factors include total response size (<= 2MB) and individual entity size ( <= 200KB).

## Availability

Note: This code sample accompanies the Nutanix.dev article [Nutanix v4 APIs and SDKs: Understanding Response Truncation](https://www.nutanix.dev/2026/12/16/nutanix-v4-apis-and-sdks-understanding-response-truncation/).

## Requirements

- Python 3.9.*
- [`uv`](https://docs.astral.sh/uv/)
- The `tme` module from [nutanixdev/tme-public](https://github.com/nutanixdev/tme-public), release `v1.0.1`, installed automatically by `uv sync`
- Access to a Nutanix Prism Central instance, running Nutanix Prism Central 7.6 or later and AOS 7.6 or later

## Usage

- Install dependencies using `uv`:

  ```
  uv sync
  ```

- Run the script:

  ```
  uv run main.py --pc_ip <prism_central_ip> --username <prism_central_username>
  ```

- The script prompts for your password
- Displays response truncation info
- CVMs and Prism Central VMs are intentionally filtered from the results

## Optional Parameters

- `--debug` show the name and extId of every VM in the list response and, for each truncated VM, each field missing from the list entries the list response dropped, with how many times it is missing (for example `disks[10-12].backing_info.disk_size_bytes: 3`). Also saves the full API response to `response_<YYYYMMDD-HHMMSS>.log` in the script directory. This file holds details of your environment, such as VM names, IP addresses and MAC addresses, so do not share it. The included `.gitignore` excludes it from Git.
- `--single`: send the same List VMs request, filtered to one VM (`$filter=extId eq '<extId>'`), then show its truncation info. Requires `--extid`. `--max` has no effect with `--single`. The specified VM is always used, even if it is a CVM or Prism Central VM.
- `--extid`: the extId of the VM to request with `--single`. Has no effect without `--single`.
- `--max`: list up to 100 VMs, the maximum page size for the v4 APIs.  Without `--max`, the response will include a maximum of 50 VMs.

## Security Notes

- The script never stores your password; it prompts for it at run time.
- SSL certificate verification is disabled in this script.  Before using this script in your own environment, consider the implications of disabling SSL certificate verification and only proceed based on practices approved by your organisation's security policies.

## Screenshots

### Default parameters:

![Script screenshot, default parameter](./screenshot_default.png "Script screenshot, default parameters")

### --debug parameter:

![Script screenshot, using --debug parameter](./screenshot_debug.png "Script screenshot, using --debug parameter")

### --single parameter:

![Script screenshot, using --single parameter](./screenshot_single.png "Script screenshot, using --single parameter")
