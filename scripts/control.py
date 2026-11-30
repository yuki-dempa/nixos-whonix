#!/usr/bin/env python3
"""Import trusted official Whonix images and guard the session VM topology."""
import argparse
from contextlib import contextmanager
import fcntl
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

NAMES = ('Whonix-Gateway', 'Whonix-Workstation')
URI = 'qemu:///session'


def run(*args, capture=False):
    return subprocess.run(args, check=True, text=True, capture_output=capture).stdout


def virsh(*args, capture=False):
    return run('virsh', '-c', URI, *args, capture=capture)


def parse_xml(text):
    if '<!DOCTYPE' in text.upper() or '<!ENTITY' in text.upper():
        raise ValueError('DTD/entities are forbidden')
    return ET.fromstring(text)


def validate(root, name):
    if root.tag != 'domain' or root.get('type') != 'kvm' or root.findtext('name') != name:
        raise ValueError('Unexpected domain identity or hypervisor')
    if any('}' in node.tag for node in root.iter()):
        raise ValueError('Namespaced extensions are forbidden')
    devices = root.find('devices')
    if devices is None:
        raise ValueError('Missing devices')
    allowed = {'emulator', 'disk', 'interface', 'controller', 'serial', 'console',
               'channel', 'graphics', 'video', 'sound', 'audio', 'input', 'memballoon', 'rng'}
    if any(node.tag not in allowed for node in devices):
        raise ValueError('Unrecognized device; review before allowing it')
    for channel in devices.findall('channel'):
        if channel.get('type') != 'spicevmc':
            raise ValueError('Host socket channels forbidden')
    for tag in ('hostdev', 'filesystem', 'redirdev', 'redirfilter'):
        if devices.find(tag) is not None:
            raise ValueError(f'Host sharing/passthrough forbidden: {tag}')
    interfaces = devices.findall('interface')
    expected = ['user', 'udp'] if name == NAMES[0] else ['udp']
    if [i.get('type') for i in interfaces] != expected:
        raise ValueError(f'{name}: unexpected NICs (expected {expected})')
    if name == NAMES[0]:
        outward = interfaces[0]
        backend = outward.find('backend')
        if backend is None or backend.get('type') != 'passt':
            raise ValueError('Gateway external NIC must use passt')
        if outward.find('source') is not None or outward.find('portForward') is not None:
            raise ValueError('Custom external source/port forwarding forbidden')
    udp = interfaces[-1]
    source = udp.find('source')
    local = source.find('local') if source is not None else None
    remote_port, local_port = ('5577', '6688') if name == NAMES[0] else ('6688', '5577')
    if (source is None or local is None or source.get('address') != '127.0.0.1'
            or local.get('address') != '127.0.0.1' or source.get('port') != remote_port
            or local.get('port') != local_port):
        raise ValueError('Internal UDP endpoint must match official loopback pair')
    graphics = devices.findall('graphics')
    if len(graphics) != 1 or graphics[0].get('type') != 'spice':
        raise ValueError('Expected one local SPICE display')
    g = graphics[0]
    listen = g.find('listen')
    if listen is None or listen.get('type') != 'none' or g.get('listen') is not None:
        raise ValueError('SPICE must not listen on a network address')
    for tag, attr in [('clipboard', 'copypaste'), ('filetransfer', 'enable')]:
        e = g.find(tag)
        if e is None or e.get(attr) != 'no':
            raise ValueError('SPICE sharing must be disabled')
    disks = devices.findall('disk')
    if len(disks) != 1 or disks[0].get('device') != 'disk':
        raise ValueError('Expected exactly one VM disk')
    driver = disks[0].find('driver')
    if driver is None or driver.get('type') != 'qcow2':
        raise ValueError('Expected QCOW2 disk')
    if disks[0].find('backingStore/source') is not None:
        raise ValueError('Backing disk sources forbidden')
    return disks[0]


@contextmanager
def session_lock():
    """Serialize profile changes by both management commands in this user session."""
    state = Path.home() / '.local/state/whonix'
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (state / 'control.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def require_workstation_slot(active):
    if 'Kali-Linux' in active:
        root = parse_xml(virsh('dumpxml', 'Kali-Linux', capture=True))
        if root.findall('devices/interface'):
            raise ValueError('Shut down Kali Tor mode before starting Whonix-Workstation')


def initialize():
    if getpass.getuser() != 'whonix' or os.geteuid() == 0:
        raise ValueError('Run from a desktop login as user whonix, without sudo')
    if not os.access('/dev/kvm', os.R_OK | os.W_OK):
        raise ValueError('/dev/kvm is unavailable; enable VT-x/AMD-V and check kvm group')
    cfg = Path.home() / '.config/libvirt/qemu.conf'
    cfg.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    expected = 'max_core = 0\nmax_processes = 0\nmax_files = 0\n'
    if cfg.exists() and cfg.read_text() != expected:
        raise ValueError(f'Review existing {cfg}; this tool will not overwrite it')
    if not cfg.exists():
        cfg.write_text(expected)
        cfg.chmod(0o600)
    run('systemctl', '--user', 'start', 'whonix-libvirtd.service')


def audit(live=False):
    for name in NAMES:
        args = ('dumpxml', name) if live else ('dumpxml', name, '--inactive')
        root = parse_xml(virsh(*args, capture=True))
        disk = validate(root, name)
        source = disk.find('source')
        expected = str(Path.home() / '.local/share/whonix/images' / (name + '.qcow2'))
        if disk.get('type') != 'file' or source is None or source.get('file') != expected:
            raise ValueError(f'{name}: unexpected disk path')
        if root.findtext('devices/emulator') != '/run/current-system/sw/bin/qemu-system-x86_64':
            raise ValueError('Unexpected QEMU executable')
    print('NIC topology and local display checks passed; this is not a traffic leak test.')


def import_pair(directory):
    directory = directory.resolve(strict=True)
    prepared = []
    target = Path.home() / '.local/share/whonix/images'
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    existing = virsh('list', '--all', '--name', capture=True).splitlines()
    for name in NAMES:
        if name in existing or (target / (name + '.qcow2')).exists():
            raise ValueError(f'{name} already exists; refusing to replace a VM or disk')
        xmls = list(directory.rglob(name + '*.xml'))
        images = list(directory.rglob(name + '*.qcow2'))
        if len(xmls) != 1 or len(images) != 1:
            raise ValueError(f'Expected one XML and one QCOW2 for {name}')
        root = parse_xml(xmls[0].read_text())
        disk = validate(root, name)
        image = images[0].resolve(strict=True)
        if not image.is_relative_to(directory):
            raise ValueError('Image escapes supplied directory')
        info = json.loads(run('qemu-img', 'info', '--output=json', str(image), capture=True))
        if info.get('format') != 'qcow2' or info.get('backing-filename'):
            raise ValueError('Expected a standalone QCOW2 without a backing file')
        disk.set('type', 'file')
        for node in disk.findall('source'):
            disk.remove(node)
        ET.SubElement(disk, 'source', {'file': str(target / (name + '.qcow2'))})
        devices = root.find('devices')
        emulator = devices.find('emulator')
        if emulator is None:
            emulator = ET.SubElement(devices, 'emulator')
        emulator.text = '/run/current-system/sw/bin/qemu-system-x86_64'
        vcpu = root.find('vcpu')
        if vcpu is None or not set(map(int, vcpu.get('cpuset', '').split(','))) <= os.sched_getaffinity(0):
            raise ValueError('Official CPU affinity is unavailable on this host')
        prepared.append((name, image, root))
    # All preflight checks finish before copying or defining anything.
    for name, image, root in prepared:
        dest = target / (name + '.qcow2')
        run('cp', '--sparse=always', '--reflink=auto', '--no-clobber', str(image), str(dest))
        xmlpath = target / (name + '.xml')
        ET.ElementTree(root).write(xmlpath, encoding='unicode')
        virsh('define', str(xmlpath))
        virsh('autostart', name, '--disable')
    audit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='action', required=True)
    imp = subs.add_parser('import', help='Import from a signature-verified extracted official archive')
    imp.add_argument('directory', type=Path)
    imp.add_argument('--signature-verified', action='store_true', required=True,
                     help='Confirm archive signature was verified against the official trusted key')
    for action in ('audit', 'start', 'stop', 'status'):
        subs.add_parser(action)
    args = parser.parse_args()
    os.umask(0o077)
    initialize()
    with session_lock():
        dispatch(args)


def dispatch(args):
    if args.action == 'import':
        import_pair(args.directory)
    elif args.action == 'audit':
        audit()
        audit(live=True)
    elif args.action == 'start':
        audit()
        active = virsh('list', '--name', capture=True).splitlines()
        require_workstation_slot(active)
        if NAMES[0] not in active:
            virsh('start', NAMES[0])
        # Gate against NIC changes on an already running Gateway too.
        validate(parse_xml(virsh('dumpxml', NAMES[0], capture=True)), NAMES[0])
        if NAMES[1] not in active:
            virsh('start', NAMES[1])
        audit(live=True)
        print('Run systemcheck inside each VM before use. Tor may still be bootstrapping.')
    elif args.action == 'stop':
        active = virsh('list', '--name', capture=True).splitlines()
        for name in reversed(NAMES):
            if name in active:
                virsh('shutdown', name)
        print('ACPI shutdown requested; use status to confirm both VMs stopped.')
    else:
        virsh('list', '--all')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ET.ParseError, subprocess.CalledProcessError) as exc:
        sys.exit(f'whonix-control: {exc}')
