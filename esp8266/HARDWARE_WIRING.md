# ESP8266 Hardware Wiring & Relay Safety Guide

## Bill of Materials
1. **Microcontroller**: ESP8266 NodeMCU v3 (Lua/CP2102) or Wemos D1 Mini
2. **PM2.5 / PM10 Sensor**: Plantower PMS5003 (UART) or Sharp GP2Y1010AU0F Optical Dust Sensor
3. **Gas / VOC Sensor**: MQ-135 Air Quality Sensor (Analog A0 via voltage divider)
4. **Temperature & Humidity**: DHT22 (AM2302) Digital Sensor
5. **Display**: 16x2 Character LCD with PCF8574 I2C Backpack (`0x27`)
6. **Alert Indicators**: Green, Yellow, Red 5mm LEDs (with 220Ω resistors) + Active Piezo Buzzer
7. **Purifier Control**: 5V Opto-isolated Single-Channel Relay Module (`SRD-05VDC-SL-C`)

## Pinout Mapping (NodeMCU ESP8266)
| Peripheral | Signal | NodeMCU Pin | GPIO |
|---|---|---|---|
| I2C LCD | SDA | `D2` | GPIO4 |
| I2C LCD | SCL | `D1` | GPIO5 |
| DHT22 | DATA | `D4` | GPIO2 |
| MQ-135 | AOUT | `A0` | ADC0 (via 10k/20k divider to 1.0V/3.3V max) |
| Air Purifier Relay | IN | `D0` | GPIO16 |
| Piezo Buzzer | + | `D8` | GPIO15 |
| Green LED | Anode | `D5` | GPIO14 |
| Yellow LED | Anode | `D6` | GPIO12 |
| Red LED | Anode | `D7` | GPIO13 |

> **AC Mains Safety Warning**: Always isolate AC mains wiring for a physical air purifier behind a properly rated opto-isolated relay module (10A/250VAC) inside an insulated enclosure. Never modify live AC cords while powered. Test the firmware first using the Django **Simulated Relay Mode** or a 5V DC fan before connecting mains hardware.
