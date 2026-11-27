import os
import xml.etree.ElementTree as ET

import xmlschema

from unittest_utils import PeakRDLTestcase


class TestSVD(PeakRDLTestcase):
    schema_path = os.path.join(PeakRDLTestcase.testdata_dir, "CMSIS-SVD_1_3_11.xsd")

    def export(self, rdl_file, *extra_args, expects_error=False):
        output = os.path.join(self.get_output_dir(), "out.svd")
        self.run_commandline([
            "svd",
            os.path.join(self.testdata_dir, rdl_file),
            "-o", output,
            *extra_args,
        ], expects_error=expects_error)
        return output

    def assert_valid_svd(self, path):
        schema = xmlschema.XMLSchema(self.schema_path)
        schema.validate(path)

    def test_device_is_schema_valid(self):
        output = self.export("svd_device.rdl", "--vendor", "ACME")
        self.assert_valid_svd(output)

    def test_device_structure(self):
        output = self.export("svd_device.rdl", "--vendor", "ACME", "--device-version", "2.1")
        device = ET.parse(output).getroot()

        self.assertEqual(device.findtext("vendor"), "ACME")
        self.assertEqual(device.findtext("name"), "svd_device")
        self.assertEqual(device.findtext("version"), "2.1")
        self.assertEqual(device.findtext("description"), "Example device for SVD export")
        self.assertEqual(device.findtext("addressUnitBits"), "8")
        self.assertEqual(device.findtext("width"), "32")
        self.assertIsNone(device.find("cpu"))

        peripherals = device.findall("peripherals/peripheral")
        self.assertEqual(
            [p.findtext("name") for p in peripherals],
            ["TIMER0", "TIMER1", "GPIO"],
        )
        self.assertEqual(peripherals[1].findtext("baseAddress"), "0x40001000")
        self.assertEqual(peripherals[0].findtext("description"), "General purpose timer")
        self.assertEqual(peripherals[0].findtext("addressBlock/size"), "0x804")

    def test_cluster_array(self):
        output = self.export("svd_device.rdl")
        device = ET.parse(output).getroot()
        timer = device.find("peripherals/peripheral[name='TIMER0']")

        cluster = timer.find("registers/cluster")
        self.assertEqual(cluster.findtext("name"), "CH[%s]")
        self.assertEqual(cluster.findtext("dim"), "2")
        self.assertEqual(cluster.findtext("dimIncrement"), "0x100")
        self.assertEqual(cluster.findtext("addressOffset"), "0x0")
        self.assertEqual(cluster.findtext("description"), "Timer channel")

        count = cluster.find("register[name='COUNT[%s]']")
        self.assertEqual(count.findtext("dim"), "4")
        self.assertEqual(count.findtext("dimIncrement"), "0x4")
        self.assertEqual(count.findtext("addressOffset"), "0x10")
        self.assertEqual(count.findtext("resetValue"), "0xDEADBEEF")
        self.assertEqual(count.findtext("resetMask"), "0xFFFFFFFF")

    def test_multidim_register_array_is_flattened(self):
        output = self.export("svd_device.rdl")
        device = ET.parse(output).getroot()
        dir_reg = device.find("peripherals/peripheral[name='GPIO']/registers/register[name='DIR[%s]']")
        self.assertEqual(dir_reg.findtext("dim"), "4")
        self.assertEqual(dir_reg.findtext("dimIncrement"), "0x4")

    def test_register_and_fields(self):
        output = self.export("svd_device.rdl")
        device = ET.parse(output).getroot()
        ctrl = device.find("peripherals/peripheral[name='TIMER0']/registers/cluster/register[name='CTRL']")

        self.assertEqual(ctrl.findtext("description"), "Control register")
        self.assertEqual(ctrl.findtext("addressOffset"), "0x0")
        self.assertEqual(ctrl.findtext("size"), "32")
        self.assertIsNone(ctrl.find("access"), "mixed field access must not produce a register access")
        self.assertEqual(ctrl.findtext("resetValue"), "0x0")
        self.assertEqual(ctrl.findtext("resetMask"), "0x107")

        fields = ctrl.findall("fields/field")
        self.assertEqual([f.findtext("name") for f in fields], ["EN", "MODE", "BUSY", "START"])

        en = fields[0]
        self.assertEqual(en.findtext("description"), "Enable")
        self.assertEqual(en.findtext("bitOffset"), "0")
        self.assertEqual(en.findtext("bitWidth"), "1")
        self.assertEqual(en.findtext("access"), "read-write")

        mode = fields[1]
        self.assertEqual(mode.findtext("bitOffset"), "1")
        self.assertEqual(mode.findtext("bitWidth"), "2")
        self.assertEqual(mode.findtext("enumeratedValues/name"), "mode_e")
        values = mode.findall("enumeratedValues/enumeratedValue")
        self.assertEqual([v.findtext("name") for v in values], ["OFF", "ONESHOT", "PERIODIC"])
        self.assertEqual([v.findtext("value") for v in values], ["0x0", "0x1", "0x2"])
        self.assertEqual(values[0].findtext("description"), "Timer disabled")
        self.assertIsNone(values[2].find("description"))

        self.assertEqual(fields[2].findtext("access"), "read-only")
        self.assertEqual(fields[3].findtext("access"), "write-only")

    def test_side_effects_and_once_access(self):
        output = self.export("svd_device.rdl")
        device = ET.parse(output).getroot()
        status = device.find("peripherals/peripheral[name='TIMER0']/registers/cluster/register[name='STATUS']")
        fields = {f.findtext("name"): f for f in status.findall("fields/field")}

        self.assertEqual(fields["OVF"].findtext("readAction"), "clear")
        self.assertEqual(fields["IRQ"].findtext("modifiedWriteValues"), "oneToClear")
        self.assertEqual(fields["LOCK"].findtext("access"), "read-writeOnce")
        self.assertEqual(fields["KEY"].findtext("access"), "writeOnce")

    def test_uniform_access_promoted_to_register(self):
        output = self.export("svd_device.rdl")
        device = ET.parse(output).getroot()
        data = device.find("peripherals/peripheral[name='GPIO']/registers/register[name='DATA']")
        self.assertEqual(data.findtext("access"), "read-write")

    def test_top_with_direct_registers_is_single_peripheral(self):
        output = self.export("structural.rdl")
        self.assert_valid_svd(output)
        device = ET.parse(output).getroot()

        peripherals = device.findall("peripherals/peripheral")
        self.assertEqual(len(peripherals), 1)
        self.assertEqual(peripherals[0].findtext("name"), "regblock")
        self.assertEqual(peripherals[0].findtext("baseAddress"), "0x0")

        r1 = peripherals[0].find("registers/register[name='r1[%s]']")
        self.assertEqual(r1.findtext("dim"), "24")
        self.assertEqual(r1.findtext("dimIncrement"), "0x4")

        sub2 = peripherals[0].find("registers/cluster[name='sub2[%s]']")
        self.assertEqual(sub2.findtext("addressOffset"), "0x2000")
        self.assertIsNotNone(sub2.find("cluster[name='sub[%s]']"))

    def test_cpu_block(self):
        output = self.export(
            "svd_device.rdl",
            "--cpu-name", "CM4",
            "--cpu-revision", "r1p0",
            "--cpu-endian", "little",
            "--nvic-prio-bits", "3",
            "--vendor-systick-config",
        )
        self.assert_valid_svd(output)
        cpu = ET.parse(output).getroot().find("cpu")
        self.assertEqual(cpu.findtext("name"), "CM4")
        self.assertEqual(cpu.findtext("revision"), "r1p0")
        self.assertEqual(cpu.findtext("endian"), "little")
        self.assertEqual(cpu.findtext("nvicPrioBits"), "3")
        self.assertEqual(cpu.findtext("vendorSystickConfig"), "true")

    def test_partial_cpu_args_is_error(self):
        self.export("svd_device.rdl", "--cpu-name", "CM4", expects_error=True)
        captured = self.capsys.readouterr()
        self.assertIn("must be specified together", captured.err)
