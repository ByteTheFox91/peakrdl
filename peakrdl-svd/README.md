# PeakRDL-svd

Export a SystemRDL register model to a
[CMSIS-SVD](https://open-cmsis-pack.github.io/svd-spec/main/index.html)
device description. The generated file conforms to schema version 1.3.

## Usage

```sh
peakrdl svd my_design.rdl -o my_design.svd --vendor "My Company" --device-version 1.2
```

Optional `--cpu-name`, `--cpu-revision` and `--cpu-endian` emit a `<cpu>` block.

## Mapping

| SystemRDL                                         | SVD                                        |
| ------------------------------------------------- | ------------------------------------------ |
| Top addrmap                                       | `<device>`                                 |
| Child addrmap or regfile of the top addrmap       | `<peripheral>`                             |
| Top addrmap that directly contains registers      | Single `<peripheral>`                      |
| Nested addrmap or regfile                         | `<cluster>`                                |
| reg                                               | `<register>`                               |
| field                                             | `<field>`                                  |
| Arrays                                            | `<dim>` and `<dimIncrement>`               |
| `sw` property                                     | `<access>`                                 |
| `onwrite` property                                | `<modifiedWriteValues>`                    |
| `onread` property                                 | `<readAction>`                             |
| `encode` property                                 | `<enumeratedValues>`                       |
| `reset` property                                  | `<resetValue>` and `<resetMask>`           |

Memories (`mem`) are skipped with a warning.
