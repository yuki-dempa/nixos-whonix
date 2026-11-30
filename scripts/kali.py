#!/usr/bin/env python3
"""Manage an isolated Kali QEMU image in the Whonix operator's session."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

import control

NAME = 'Kali-Linux'
EMULATOR = '/run/current-system/sw/bin/qemu-system-x86_64'


def image_path():
    return Path.home() / '.local/share/whonix/images/Kali-Linux.qcow2'


def make_domain():
    root = control.parse_xml('''<domain type="kvm">
      <name>Kali-Linux</name>
      <memory unit="MiB" dumpCore="off">4096</memory>
      <vcpu placement="static">2</vcpu>
      <cpu mode="host-passthrough"/>
      <os><type arch="x86_64" machine="q35">hvm</type><boot dev="hd"/></os>
      <features><acpi/><apic/><vmport state="off"/></features>
      <clock offset="utc"/>
      <on_poweroff>destroy</on_poweroff><on_reboot>restart</on_reboot><on_crash>destroy</on_crash>
      <devices>
        <disk type="file" device="disk">
          <driver name="qemu" type="qcow2"/>
          <target dev="vda" bus="virtio"/>
        </disk>
        <graphics type="spice" autoport="yes">
          <listen type="none"/><clipboard copypaste="no"/><filetransfer enable="no"/>
        </graphics>
        <video><model type="virtio" heads="1" primary="yes"><acceleration accel3d="no"/></model></video>
        <memballoon model="none"/>
        <rng model="virtio"><backend model="random">/dev/urandom</backend></rng>
      </devices>
    </domain>''')
    ET.SubElement(root.find('devices'), 'emulator').text = EMULATOR
    ET.SubElement(root.find('devices/disk'), 'source', {'file': str(image_path())})
    return root


def network_mode(root):
    interfaces = root.findall('devices/interface')
    if not interfaces:
        return 'offline'
    # Reuse the Whonix checks for the single Gateway-only UDP interface,
    # local SPICE and prohibited host sharing. Adjust identity only in a copy.
    check = ET.fromstring(ET.tostring(root))
    check.find('name').text = control.NAMES[1]
    control.validate(check, control.NAMES[1])
    return 'tor'


def validate(root):
    if root.findtext('name') != NAME:
        raise ValueError('Unexpected Kali domain identity')
    mode = network_mode(root)
    # Apply the same sharing checks to the NIC-less profile too.
    check = ET.fromstring(ET.tostring(root))
    check.find('name').text = control.NAMES[1]
    if mode == 'offline':
        add_internal_nic(check)
    disk = control.validate(check, control.NAMES[1])
    source = disk.find('source')
    if disk.get('type') != 'file' or source is None or source.get('file') != str(image_path()):
        raise ValueError('Unexpected Kali disk path')
    if root.findtext('devices/emulator') != EMULATOR:
        raise ValueError('Unexpected QEMU executable')
    return mode


def add_internal_nic(root):
    nic = ET.SubElement(root.find('devices'), 'interface', {'type': 'udp'})
    source = ET.SubElement(nic, 'source', {'address': '127.0.0.1', 'port': '6688'})
    ET.SubElement(source, 'local', {'address': '127.0.0.1', 'port': '5577'})
    ET.SubElement(nic, 'model', {'type': 'virtio'})


def set_mode(root, mode):
    validate(root)
    for nic in root.findall('devices/interface'):
        root.find('devices').remove(nic)
    if mode == 'tor':
        add_internal_nic(root)
    elif mode != 'offline':
        raise ValueError('Unknown network mode')
    validate(root)
    return root


def define(root):
    xml = image_path().with_suffix('.xml')
    ET.ElementTree(root).write(xml, encoding='unicode')
    control.virsh('define', str(xml))
    control.virsh('autostart', NAME, '--disable')


def import_image(image):
    existing = control.virsh('list', '--all', '--name', capture=True).splitlines()
    dest = image_path()
    if NAME in existing or dest.exists():
        raise ValueError('Kali VM/disk exists; refusing to overwrite it')
    image = image.resolve(strict=True)
    info = json.loads(control.run('qemu-img', 'info', '--output=json', str(image), capture=True))
    data = info.get('format-specific', {}).get('data', {})
    if info.get('format') != 'qcow2' or info.get('backing-filename') or data.get('data-file'):
        raise ValueError('Expected a standalone QCOW2 without backing/external data files')
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    root = make_domain()
    validate(root)
    control.run('cp', '--sparse=always', '--reflink=auto', '--no-clobber', str(image), str(dest))
    define(root)
    print('Kali imported offline, 4 GiB RAM / 2 vCPU; change the vendor default password on first login.')


def require_exclusive(active, mode):
    if mode == 'tor' and control.NAMES[1] in active:
        raise ValueError('Shut down Whonix-Workstation first; Kali and Workstation share one Gateway UDP slot')


def start(tor=False):
    active = control.virsh('list', '--name', capture=True).splitlines()
    if NAME in active:
        validate(control.parse_xml(control.virsh('dumpxml', NAME, capture=True)))
        raise ValueError('Kali is already active; shut it down completely before starting or changing its profile')
    mode = 'tor' if tor else 'offline'
    require_exclusive(active, mode)
    root = control.parse_xml(control.virsh('dumpxml', NAME, '--inactive', capture=True))
    validate(root)
    if tor:
        # Validate persistent and (if active) live Gateway before using it.
        gateway = control.parse_xml(control.virsh('dumpxml', control.NAMES[0], '--inactive', capture=True))
        control.validate(gateway, control.NAMES[0])
        if control.NAMES[0] in active:
            control.validate(control.parse_xml(control.virsh('dumpxml', control.NAMES[0], capture=True)), control.NAMES[0])
    define(set_mode(root, mode))
    if tor and control.NAMES[0] not in active:
        control.virsh('start', control.NAMES[0])
        control.validate(control.parse_xml(control.virsh('dumpxml', control.NAMES[0], capture=True)), control.NAMES[0])
    control.virsh('start', NAME)
    validate(control.parse_xml(control.virsh('dumpxml', NAME, capture=True)))
    print(f'Kali started: {mode}. Tor mode requires the static IP configuration in docs/kali.md.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='action', required=True)
    imp = subs.add_parser('import')
    imp.add_argument('image', type=Path)
    imp.add_argument('--signature-verified', action='store_true', required=True,
                     help='Confirm signed vendor checksums and the archive checksum were verified before extraction')
    start_parser = subs.add_parser('start')
    start_parser.add_argument('--tor', action='store_true', help='Use Whonix Gateway; requires Workstation stopped')
    for action in ('stop', 'audit', 'status'):
        subs.add_parser(action)
    args = parser.parse_args()
    os.umask(0o077)
    control.initialize()
    with control.session_lock():
        if args.action == 'import':
            import_image(args.image)
        elif args.action == 'start':
            start(args.tor)
        elif args.action == 'stop':
            control.virsh('shutdown', NAME)
            print('Shutdown requested; confirm status before switching profiles.')
        elif args.action == 'audit':
            for options in (('--inactive',), ()):
                root = control.parse_xml(control.virsh('dumpxml', NAME, *options, capture=True))
                print(f'Kali {"persistent" if options else "current"} profile: {validate(root)}')
        else:
            control.virsh('list', '--all')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ET.ParseError, subprocess.CalledProcessError) as exc:
        sys.exit(f'kali-control: {exc}')
