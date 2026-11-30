import importlib.util
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('control', BASE / 'scripts/control.py')
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class TopologyTests(unittest.TestCase):
    def load(self, name='Whonix-Workstation'):
        return control.parse_xml((BASE / 'tests/fixtures' / (name + '.xml')).read_text())

    def test_official_pair(self):
        for name in control.NAMES:
            control.validate(self.load(name), name)

    def test_extra_external_nic_is_rejected(self):
        root = self.load()
        ET.SubElement(root.find('devices'), 'interface', {'type': 'user'})
        with self.assertRaises(ValueError):
            control.validate(root, control.NAMES[1])

    def test_internal_network_cannot_bind_lan(self):
        for name in control.NAMES:
            root = self.load(name)
            root.find("devices/interface[@type='udp']/source/local").set('address', '0.0.0.0')
            with self.assertRaises(ValueError):
                control.validate(root, name)

    def test_shared_filesystem_and_host_socket_are_rejected(self):
        for tag, attrs in [('filesystem', {}), ('hostdev', {}), ('vsock', {}),
                           ('channel', {'type': 'unix'})]:
            root = self.load()
            ET.SubElement(root.find('devices'), tag, attrs)
            with self.assertRaises(ValueError):
                control.validate(root, control.NAMES[1])

    def test_clipboard_and_remote_spice_are_rejected(self):
        for path, attr, value in [('devices/graphics/clipboard', 'copypaste', 'yes'),
                                  ('devices/graphics/filetransfer', 'enable', 'yes'),
                                  ('devices/graphics/listen', 'type', 'address')]:
            root = self.load()
            root.find(path).set(attr, value)
            with self.assertRaises(ValueError):
                control.validate(root, control.NAMES[1])

    def test_qemu_commandline_and_dtd_are_rejected(self):
        root = self.load()
        ET.SubElement(root, '{http://libvirt.org/schemas/domain/qemu/1.0}commandline')
        with self.assertRaises(ValueError):
            control.validate(root, control.NAMES[1])
        with self.assertRaises(ValueError):
            control.parse_xml('<!DOCTYPE domain [<!ENTITY x "unsafe">]><domain/>')


if __name__ == '__main__':
    unittest.main()
