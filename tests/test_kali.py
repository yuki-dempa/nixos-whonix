from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'scripts'))
import control
import kali


class KaliTests(unittest.TestCase):
    def test_new_vm_is_offline_and_sized_for_16gb_host(self):
        root = kali.make_domain()
        self.assertEqual(kali.validate(root), 'offline')
        self.assertEqual(root.findtext('memory'), '4096')
        self.assertEqual(root.findtext('vcpu'), '2')

    def test_offline_tor_roundtrip(self):
        root = kali.make_domain()
        disk = ET.tostring(root.find('devices/disk'))
        self.assertEqual(kali.validate(kali.set_mode(root, 'tor')), 'tor')
        source = root.find('devices/interface/source')
        self.assertEqual(source.attrib, {'address': '127.0.0.1', 'port': '6688'})
        self.assertEqual(source.find('local').attrib, {'address': '127.0.0.1', 'port': '5577'})
        self.assertEqual(kali.validate(kali.set_mode(root, 'offline')), 'offline')
        self.assertEqual(ET.tostring(root.find('devices/disk')), disk)

    def test_extra_external_nic_and_lan_bind_are_rejected(self):
        for profile in ('offline', 'tor'):
            root = kali.set_mode(kali.make_domain(), profile)
            ET.SubElement(root.find('devices'), 'interface', {'type': 'user'})
            with self.assertRaises(ValueError):
                kali.validate(root)
        root = kali.set_mode(kali.make_domain(), 'tor')
        root.find('devices/interface/source/local').set('address', '0.0.0.0')
        with self.assertRaises(ValueError):
            kali.validate(root)

    def test_sharing_and_wrong_disk_are_rejected_offline(self):
        for tag in ('filesystem', 'hostdev', 'vsock'):
            root = kali.make_domain()
            ET.SubElement(root.find('devices'), tag)
            with self.assertRaises(ValueError):
                kali.validate(root)
        root = kali.make_domain()
        root.find('devices/disk/source').set('file', '/tmp/other.qcow2')
        with self.assertRaises(ValueError):
            kali.validate(root)

    def test_kali_tor_refuses_running_workstation_before_mutation(self):
        with patch.object(control, 'virsh', return_value=control.NAMES[1] + '\n') as virsh:
            with patch.object(kali, 'define') as define:
                with self.assertRaises(ValueError):
                    kali.start(tor=True)
                define.assert_not_called()
                self.assertEqual(virsh.call_count, 1)
        kali.require_exclusive([control.NAMES[1]], 'offline')

    def test_whonix_refuses_kali_tor_but_allows_offline(self):
        for mode in ('offline', 'tor'):
            xml = ET.tostring(kali.set_mode(kali.make_domain(), mode), encoding='unicode')
            with patch.object(control, 'virsh', return_value=xml):
                if mode == 'tor':
                    with self.assertRaises(ValueError):
                        control.require_workstation_slot([kali.NAME])
                else:
                    control.require_workstation_slot([kali.NAME])

    def test_default_start_resets_persisted_tor_profile(self):
        persisted = ET.tostring(kali.set_mode(kali.make_domain(), 'tor'), encoding='unicode')
        live = ET.tostring(kali.make_domain(), encoding='unicode')
        def fake_virsh(*args, **kwargs):
            if args[0] == 'list':
                return ''
            if args[0] == 'dumpxml':
                return persisted if '--inactive' in args else live
            return ''
        with patch.object(control, 'virsh', side_effect=fake_virsh) as virsh:
            with patch.object(kali, 'define') as define:
                kali.start()
                self.assertEqual(kali.validate(define.call_args.args[0]), 'offline')
                virsh.assert_any_call('start', kali.NAME)
                self.assertFalse(any(c.args == ('start', control.NAMES[0]) for c in virsh.call_args_list))

    def test_existing_kali_cannot_change_profile_while_running(self):
        xml = ET.tostring(kali.make_domain(), encoding='unicode')
        with patch.object(control, 'virsh', side_effect=[kali.NAME + '\n', xml]):
            with patch.object(kali, 'define') as define:
                with self.assertRaises(ValueError):
                    kali.start(tor=True)
                define.assert_not_called()

    def test_import_refuses_existing_disk_without_opening_image(self):
        with patch.object(control, 'virsh', return_value=kali.NAME + '\n'):
            with patch.object(control, 'run') as run:
                with self.assertRaises(ValueError):
                    kali.import_image(Path('/does/not/exist'))
                run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
