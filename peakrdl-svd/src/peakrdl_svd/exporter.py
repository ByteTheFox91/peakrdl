from typing import TYPE_CHECKING, Dict, Iterator, List, Optional, Tuple, Type
from dataclasses import dataclass
import xml.etree.ElementTree as ET

from systemrdl.node import AddrmapNode, RegfileNode, RegNode, FieldNode, MemNode
from systemrdl.rdltypes import AccessType, OnWriteType, OnReadType

if TYPE_CHECKING:
    from systemrdl.node import AddressableNode, Node
    from systemrdl.rdltypes import UserEnum

SCHEMA_VERSION = "1.3"
ADDRESS_UNIT_BITS = 8
DEFAULT_DEVICE_WIDTH = 32

ACCESS_MAP: Dict[AccessType, str] = {
    AccessType.rw: "read-write",
    AccessType.r: "read-only",
    AccessType.w: "write-only",
    AccessType.rw1: "read-writeOnce",
    AccessType.w1: "writeOnce",
}

MODIFIED_WRITE_MAP: Dict[OnWriteType, str] = {
    OnWriteType.woclr: "oneToClear",
    OnWriteType.woset: "oneToSet",
    OnWriteType.wot: "oneToToggle",
    OnWriteType.wzc: "zeroToClear",
    OnWriteType.wzs: "zeroToSet",
    OnWriteType.wzt: "zeroToToggle",
    OnWriteType.wclr: "clear",
    OnWriteType.wset: "set",
    OnWriteType.wuser: "modify",
}

READ_ACTION_MAP: Dict[OnReadType, str] = {
    OnReadType.rclr: "clear",
    OnReadType.rset: "set",
    OnReadType.ruser: "modify",
}


@dataclass
class CpuInfo:
    """
    Contents of the optional SVD ``<cpu>`` element.
    """
    name: str
    revision: str
    endian: str
    nvic_prio_bits: int = 4
    vendor_systick_config: bool = False


def _hex(value: int) -> str:
    return f"0x{value:X}"


def _bool(value: bool) -> str:
    return "true" if value else "false"


def _description(node: 'Node') -> Optional[str]:
    desc = node.get_property("desc")
    if desc is None:
        return None
    desc = " ".join(desc.split())
    return desc or None


def _add_text(parent: ET.Element, tag: str, text: str) -> ET.Element:
    elem = ET.SubElement(parent, tag)
    elem.text = text
    return elem


def _add_optional_description(parent: ET.Element, node: 'Node') -> None:
    desc = _description(node)
    if desc is not None:
        _add_text(parent, "description", desc)


def _indent(elem: ET.Element, level: int = 0) -> None:
    pad = "\n" + ("  " * level)
    if len(elem) > 0:
        if not (elem.text and elem.text.strip()):
            elem.text = pad + "  "
        for child in elem:
            _indent(child, level + 1)
            child.tail = pad + "  "
        elem[-1].tail = pad
    if level > 0 and not (elem.tail and elem.tail.strip()):
        elem.tail = pad


class SVDExporter:
    """
    Converts an elaborated SystemRDL register model into a CMSIS-SVD document.
    """

    def __init__(
        self,
        vendor: Optional[str] = None,
        device_version: str = "1.0",
        cpu: Optional[CpuInfo] = None,
    ) -> None:
        self.vendor = vendor
        self.device_version = device_version
        self.cpu = cpu

    def export(self, top_node: AddrmapNode, path: str) -> None:
        device = self.build_device(top_node)
        _indent(device)
        tree = ET.ElementTree(device)
        tree.write(path, encoding="utf-8", xml_declaration=True)

    def build_device(self, top_node: AddrmapNode) -> ET.Element:
        device = ET.Element("device", {
            "schemaVersion": SCHEMA_VERSION,
            "xmlns:xs": "http://www.w3.org/2001/XMLSchema-instance",
            "xs:noNamespaceSchemaLocation": "CMSIS-SVD.xsd",
        })
        if self.vendor:
            _add_text(device, "vendor", self.vendor)
        _add_text(device, "name", top_node.inst_name)
        _add_text(device, "version", self.device_version)
        _add_text(device, "description", _description(top_node) or top_node.inst_name)
        if self.cpu is not None:
            self._add_cpu(device)
        _add_text(device, "addressUnitBits", str(ADDRESS_UNIT_BITS))
        _add_text(device, "width", str(self._device_width(top_node)))

        peripherals = ET.SubElement(device, "peripherals")
        for node in self._peripheral_nodes(top_node):
            self._add_peripheral(peripherals, node)
        return device

    def _add_cpu(self, device: ET.Element) -> None:
        assert self.cpu is not None
        cpu = ET.SubElement(device, "cpu")
        _add_text(cpu, "name", self.cpu.name)
        _add_text(cpu, "revision", self.cpu.revision)
        _add_text(cpu, "endian", self.cpu.endian)
        _add_text(cpu, "nvicPrioBits", str(self.cpu.nvic_prio_bits))
        _add_text(cpu, "vendorSystickConfig", _bool(self.cpu.vendor_systick_config))

    def _device_width(self, top_node: AddrmapNode) -> int:
        widths = [reg.get_property("regwidth") for reg in top_node.registers()]
        return max(widths, default=DEFAULT_DEVICE_WIDTH)

    def _peripheral_nodes(self, top_node: AddrmapNode) -> Iterator['AddressableNode']:
        has_direct_registers = any(isinstance(child, RegNode) for child in top_node.children())
        if has_direct_registers:
            yield top_node
            return
        for child in top_node.children():
            if isinstance(child, (AddrmapNode, RegfileNode)):
                yield child
            else:
                self._warn_skipped(child)

    def _warn_skipped(self, node: 'Node') -> None:
        node.env.msg.warning(
            f"SVD exporter skipped '{node.get_path()}': {node.component_type_name} is not supported here",
            node.inst_src_ref,
        )

    def _add_dim(self, parent: ET.Element, node: 'AddressableNode') -> str:
        """
        Emits dim elements for array nodes. Returns the SVD name of the node.
        Multi-dimensional arrays are flattened, since SystemRDL arrays are
        always laid out contiguously in row-major order.
        """
        if not node.is_array:
            return node.inst_name
        assert node.array_stride is not None
        _add_text(parent, "dim", str(node.n_elements))
        _add_text(parent, "dimIncrement", _hex(node.array_stride))
        return f"{node.inst_name}[%s]"

    def _add_peripheral(self, parent: ET.Element, node: 'AddressableNode') -> None:
        peripheral = ET.SubElement(parent, "peripheral")
        name = self._add_dim(peripheral, node)
        _add_text(peripheral, "name", name)
        _add_optional_description(peripheral, node)
        _add_text(peripheral, "baseAddress", _hex(node.raw_absolute_address))

        block = ET.SubElement(peripheral, "addressBlock")
        _add_text(block, "offset", "0")
        _add_text(block, "size", _hex(node.size))
        _add_text(block, "usage", "registers")

        registers = ET.SubElement(peripheral, "registers")
        self._add_children(registers, node)
        if len(registers) == 0:
            peripheral.remove(registers)

    def _add_children(self, parent: ET.Element, node: 'AddressableNode') -> None:
        for child in node.children():
            if isinstance(child, RegNode):
                self._add_register(parent, child)
            elif isinstance(child, (AddrmapNode, RegfileNode)):
                self._add_cluster(parent, child)
            elif isinstance(child, MemNode):
                self._warn_skipped(child)

    def _add_cluster(self, parent: ET.Element, node: 'AddressableNode') -> None:
        cluster = ET.SubElement(parent, "cluster")
        name = self._add_dim(cluster, node)
        _add_text(cluster, "name", name)
        _add_text(cluster, "description", _description(node) or node.inst_name)
        _add_text(cluster, "addressOffset", _hex(node.raw_address_offset))
        self._add_children(cluster, node)

    def _add_register(self, parent: ET.Element, node: RegNode) -> None:
        fields = list(node.fields())

        register = ET.SubElement(parent, "register")
        name = self._add_dim(register, node)
        _add_text(register, "name", name)
        _add_optional_description(register, node)
        _add_text(register, "addressOffset", _hex(node.raw_address_offset))
        _add_text(register, "size", str(node.get_property("regwidth")))

        access = self._register_access(fields)
        if access is not None:
            _add_text(register, "access", access)

        reset_value, reset_mask = self._reset(fields)
        if reset_mask != 0:
            _add_text(register, "resetValue", _hex(reset_value))
            _add_text(register, "resetMask", _hex(reset_mask))

        if fields:
            fields_elem = ET.SubElement(register, "fields")
            for field in fields:
                self._add_field(fields_elem, field)

    def _register_access(self, fields: List[FieldNode]) -> Optional[str]:
        accesses = {ACCESS_MAP[f.get_property("sw")] for f in fields}
        if len(accesses) == 1:
            return accesses.pop()
        return None

    def _reset(self, fields: List[FieldNode]) -> Tuple[int, int]:
        value = 0
        mask = 0
        for field in fields:
            reset = field.get_property("reset")
            if isinstance(reset, int):
                field_mask = ((1 << field.width) - 1) << field.lsb
                mask |= field_mask
                value |= (reset << field.lsb) & field_mask
        return value, mask

    def _add_field(self, parent: ET.Element, node: FieldNode) -> None:
        field = ET.SubElement(parent, "field")
        _add_text(field, "name", node.inst_name)
        _add_optional_description(field, node)
        _add_text(field, "bitOffset", str(node.lsb))
        _add_text(field, "bitWidth", str(node.width))
        _add_text(field, "access", ACCESS_MAP[node.get_property("sw")])

        onwrite = node.get_property("onwrite")
        if onwrite is not None:
            _add_text(field, "modifiedWriteValues", MODIFIED_WRITE_MAP[onwrite])

        onread = node.get_property("onread")
        if onread is not None:
            _add_text(field, "readAction", READ_ACTION_MAP[onread])

        encode = node.get_property("encode")
        if encode is not None:
            self._add_enum(field, encode)

    def _add_enum(self, parent: ET.Element, encode: 'Type[UserEnum]') -> None:
        enum = ET.SubElement(parent, "enumeratedValues")
        _add_text(enum, "name", encode.__name__)
        for member in encode:
            value = ET.SubElement(enum, "enumeratedValue")
            _add_text(value, "name", member.name)
            if member.rdl_desc:
                _add_text(value, "description", " ".join(member.rdl_desc.split()))
            _add_text(value, "value", _hex(member.value))
