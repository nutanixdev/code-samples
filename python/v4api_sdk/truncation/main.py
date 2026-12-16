"""
Use the Nutanix v4 API SDKs to list 50 virtual machines (100 with --max)
and show how the list response has been truncated
Requires Prism Central 7.6 or later and AOS 7.6 or later
Author: Chris Rasmussen, Senior Technical Marketing Engineer, Nutanix
Date: December 2026
"""

import sys
import json
import uuid
import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path
import urllib3
from rich import print

import ntnx_vmm_py_client
from ntnx_vmm_py_client.rest import ApiException as VMMException

# small library that manages commonly-used tasks across these code samples
from tme.utils import Utils

# OData filter that leaves CVMs and Prism Central VMs out of the VM list
# both follow Nutanix naming, e.g. NTNX-<ip>-PCVM-<id> or NTNX-<block>-A-CVM
# description is not filterable, so the VM name is the only reliable match
EXCLUDE_INFRASTRUCTURE_VMS = (
    "not (startswith(name, 'NTNX-') and "
    "(contains(name, '-PCVM') or contains(name, '-CVM')))"
)


def truncated_lists(list_vm, get_vm):
    """
    compare each list in the VM (disks, nics etc) between the LIST and GET responses
    a truncated LIST response drops every entry after the cutoff, so counting entries is enough
    returns (name, returned, total) for each truncated list, e.g. ("disks", 10, 13)
    """
    cutoffs = []
    for key, entries in get_vm.items():
        if isinstance(entries, list):
            returned = len(list_vm.get(key) or [])
            if returned < len(entries):
                cutoffs.append((key, returned, len(entries)))
    return cutoffs


def field_paths(value, path=""):
    """
    yield the path of every populated field in a list entry, e.g. backing_info.disk_size_bytes
    nested list indexes become [*] so the same field always has the same path
    a field inside a nested list is yielded once per nested item
    SDK-internal fields starting with an underscore are skipped
    """
    if isinstance(value, dict):
        for key, child in value.items():
            if not key.startswith("_"):
                yield from field_paths(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for child in value:
            yield from field_paths(child, f"{path}[*]")
    elif value is not None:
        yield path


def main():

    """
    suppress warnings about insecure connections
    please consider the security implications before
    doing this in a production environment
    """
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    # check for the optional --debug, --max, --single and --extid flags
    # remaining arguments are passed through to utils.get_environment()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--debug", action="store_true", help="Show every VM and save the response to file")
    parser.add_argument("--max", action="store_true", help="Request the maximum page size (100 VMs) instead of 50")
    parser.add_argument("--single", action="store_true", help="List only the VM specified with --extid")
    parser.add_argument("--extid", help="extId of the VM to list when --single is specified")
    args, sys.argv[1:] = parser.parse_known_args()

    # --single needs a valid extId; validating it as a UUID also stops
    # anything else being added to the $filter expression
    if args.single:
        if not args.extid:
            parser.error("--single requires --extid")
        try:
            args.extid = str(uuid.UUID(args.extid))
        except ValueError:
            parser.error(f"--extid is not a valid extId: {args.extid}")

    utils = Utils()
    script_config = utils.get_environment()

    try:

        # configure the Prism Central connection settings for the VMM namespace
        vmm_config = ntnx_vmm_py_client.Configuration()
        vmm_config.host = script_config.pc_ip
        vmm_config.port = "9440"
        vmm_config.username = script_config.pc_username
        vmm_config.password = script_config.pc_password
        vmm_config.verify_ssl = False

        vmm_client = ntnx_vmm_py_client.ApiClient(configuration=vmm_config)
        vmm_instance = ntnx_vmm_py_client.api.VmApi(api_client=vmm_client)

        # with --single, filter the LIST request to the specified VM
        # otherwise list up to 50 VMs (100 with --max), leaving out CVMs and Prism Central VMs
        if args.single:
            print(f"Building VM list (single VM, extId {args.extid}) ...")
            vm_filter, vm_limit = f"extId eq '{args.extid}'", 1
        else:
            vm_filter, vm_limit = EXCLUDE_INFRASTRUCTURE_VMS, 100 if args.max else 50
            print(f"Building VM list (limit {vm_limit}) ...")
        vm_list = vmm_instance.list_vms(async_req=False, _limit=vm_limit, _filter=vm_filter)
        truncated_response = vm_list.to_dict()

        # save the response data to file when --debug is specified
        if args.debug:
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            log_file = Path(__file__).parent / f"response_{timestamp}.log"
            log_file.write_text(json.dumps(truncated_response, indent=4, default=str))
            print(f"Response data saved to {log_file}")

        user_vms = vm_list.data or []
        if not user_vms:
            print("No VMs found.")
            sys.exit()
        print(f"VMs found: {len(user_vms)}")
        if args.debug:
            for vm in user_vms:
                print(f"VM name: {vm.name} ({vm.ext_id})")

        # the response metadata says whether the list was truncated and, if so, which entries
        is_truncated = any(
            flag.name == "isTruncated" and flag.value for flag in vm_list.metadata.flags or []
        )
        if not is_truncated:
            print("VM list response is not truncated.")
            sys.exit()
        truncated_indexes = next(
            item.value for item in vm_list.metadata.extra_info if item.name == "truncatedIndexes"
        )
        print(f"VM list response is truncated.  Truncated VMs: {len(truncated_indexes)} of {len(user_vms)}")

        # get the full details of each truncated VM and compare its lists with the LIST response
        # each GET response also replaces its truncated entry, for the size comparison below
        print("\nLists truncated in the VM list response:")
        full_response = vm_list.to_dict()
        for index in truncated_indexes:
            list_vm = truncated_response["data"][index]
            get_vm = vmm_instance.get_vm_by_id(list_vm["ext_id"]).data.to_dict()
            full_response["data"][index] = get_vm
            cutoffs = truncated_lists(list_vm, get_vm)
            summary = ", ".join(f"{key} {returned} of {total}" for key, returned, total in cutoffs)
            print(f"{list_vm['name']}: {summary or 'no lists truncated'}")

            # with --debug, show each field missing from the dropped entries and how many times
            # e.g. disks[10-12].backing_info.disk_size_bytes: 3
            if args.debug:
                for key, returned, total in cutoffs:
                    counts = Counter(
                        # dict.fromkeys() counts each field once per entry, even inside a nested list,
                        # and keeps the fields in response order
                        path for entry in get_vm[key][returned:] for path in dict.fromkeys(field_paths(entry))
                    )
                    indexes = f"{returned}" if total - returned == 1 else f"{returned}-{total - 1}"
                    for path, count in counts.items():
                        print(f"  {key}[{indexes}].{path}: {count}")

        # compare the size of the list response with and without truncation
        truncated_size = len(json.dumps(truncated_response, default=str))
        full_size = len(json.dumps(full_response, default=str))
        difference = full_size - truncated_size
        print()
        print(f"Truncated response size: {truncated_size:,} bytes")
        print(f"Full response size:      {full_size:,} bytes")
        print(
            f"Difference:              {difference:,} bytes "
            f"({difference / truncated_size:.1%} larger without truncation)"
        )

    except VMMException as vmm_exception:
        # any API error lands here, not only authentication failures
        print(
            f"The API request failed (HTTP status {vmm_exception.status}: {vmm_exception.reason}).  "
            f"Check the Prism Central address, your username and password, then try again."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
