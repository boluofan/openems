# Eastron 电表 Modbus 协议文档

本目录存放从**厂商官方渠道**获取的原始 PDF，供自研 Modbus 驱动开发参考。

## 文件清单

| 文件 | 型号 | 版本 | 页数 | 官方来源 |
|-|-|-|-|-|
| `SDM120-MODBUS_Protocol.pdf` | SDM120-Modbus（单相导轨表） | V2.4 | 9 | [Eastron Europe 官网](https://www.eastroneurope.com/images/uploads/products/protocol/SDM120-MODBUS_Protocol.pdf) |
| `SDM630_MODBUS_Protocol.pdf` | SDM630-Modbus（三相导轨表） | V1.8 | 22 | [Eastron Europe 官网](https://www.eastroneurope.com/images/uploads/products/protocol/SDM630_MODBUS_Protocol.pdf) |

## 说明

- 两份均为厂商官网公开下载页直接获取的原始文件，未经修改，无协议限制。
- 官网资料中心：<https://www.eastrongroup.com/download>（SDM630 系列用户手册、数据表；协议文档在 eastroneurope.com 的 protocol 目录）。

## 使用注意

- 协议文档中的寄存器地址有两种表述：`3xxxxx` / `4xxxxx` 是 1-based 的寄存器编号，实际 Modbus 帧中的起始地址为 0-based（如 30001 → 0x0000，40001 → 0x0000）。
- 数据均为 32-bit IEEE 754 浮点，占两个连续 16-bit 寄存器，高字在前（默认，可通过 Holding Register "Register Order" 修改）。
- 读取用功能码 04（Input Registers）/ 03（Holding Registers），写入用 16；请求必须是偶数个寄存器。
- 现场选型时注意：不同派生型号（SDM630-MCT、SDM630-TCP、SDM630-DI、SDM630-EV 等）寄存器表有差异，以对应型号手册为准。
