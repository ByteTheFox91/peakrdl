from typing import TYPE_CHECKING, Optional

from peakrdl.plugins.exporter import ExporterSubcommandPlugin

from .exporter import SVDExporter, CpuInfo

if TYPE_CHECKING:
    import argparse
    from systemrdl.node import AddrmapNode


class Exporter(ExporterSubcommandPlugin):
    short_desc = "Export the register model to a CMSIS-SVD device description"
    long_desc = (
        "Export the register model to a CMSIS-SVD device description. "
        "Each child addrmap or regfile of the top addrmap becomes a peripheral. "
        "If the top addrmap directly contains registers, it becomes the only peripheral."
    )

    def add_exporter_arguments(self, arg_group: 'argparse._ActionsContainer') -> None:
        arg_group.add_argument(
            "--vendor",
            default=None,
            help="Vendor name string. Omitted if not specified"
        )
        arg_group.add_argument(
            "--device-version",
            default="1.0",
            help="Version string of the device description. [1.0]"
        )
        arg_group.add_argument(
            "--cpu-name",
            default=None,
            help="CPU name, e.g. CM4. Emits a <cpu> element. Requires --cpu-revision and --cpu-endian"
        )
        arg_group.add_argument(
            "--cpu-revision",
            default=None,
            help="CPU revision, e.g. r1p0"
        )
        arg_group.add_argument(
            "--cpu-endian",
            choices=["little", "big", "selectable", "other"],
            default=None,
            help="CPU endianness"
        )
        arg_group.add_argument(
            "--nvic-prio-bits",
            type=int,
            default=4,
            help="Number of NVIC priority bits. Only used with --cpu-name. [4]"
        )
        arg_group.add_argument(
            "--vendor-systick-config",
            action="store_true",
            default=False,
            help="Mark the SysTick timer as vendor specific. Only used with --cpu-name"
        )

    def do_export(self, top_node: 'AddrmapNode', options: 'argparse.Namespace') -> None:
        exporter = SVDExporter(
            vendor=options.vendor,
            device_version=options.device_version,
            cpu=self._cpu_info(top_node, options),
        )
        exporter.export(top_node, options.output)

    def _cpu_info(self, top_node: 'AddrmapNode', options: 'argparse.Namespace') -> Optional[CpuInfo]:
        cpu_args = (options.cpu_name, options.cpu_revision, options.cpu_endian)
        if all(arg is None for arg in cpu_args):
            return None
        if any(arg is None for arg in cpu_args):
            top_node.env.msg.fatal("--cpu-name, --cpu-revision and --cpu-endian must be specified together")
        return CpuInfo(
            name=options.cpu_name,
            revision=options.cpu_revision,
            endian=options.cpu_endian,
            nvic_prio_bits=options.nvic_prio_bits,
            vendor_systick_config=options.vendor_systick_config,
        )
