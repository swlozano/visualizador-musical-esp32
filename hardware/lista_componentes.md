# Lista de componentes

## Electrónica

| # | Componente | Cantidad | Notas |
|:-:|:-----------|:--------:|:------|
| 1 | **ESP32 DevKit V1** (30 pines) | 1 | Con USB (CP2102 o CH340) |
| 2 | **Display 5641AS** 4 dígitos, 0.56", cátodo común | 1 | 12 pines, multiplexado |
| 3 | **Transistor NPN** (2N2222 / BC337 / PN2222) | 4 | ≥ 200 mA. Para 150 Ω vale también BC547 |
| 4 | **Resistencia 150 Ω** (1/4 W) | 8 | Una por segmento (A–G + DP) |
| 5 | **Resistencia 1 kΩ** (1/4 W) | 4 | Una por base de transistor |
| 6 | **Condensador 100 µF** (electrolítico) | 1 | Entre 3V3 y GND (opcional, recomendado) |
| 7 | **Protoboard** 830 puntos | 1 | |
| 8 | **Cables dupont** macho-macho | ~20 | |
| 9 | **Cable USB** (datos) | 1 | Para conectar el ESP32 al Mac |

## Cables recomendados (colores)

| Color | Uso |
|:------|:----|
| Rojo | 3V3 |
| Negro | GND |
| 8 colores distintos | Los 8 segmentos (A–G, DP) |
| Otros 4 | Los 4 dígitos (DIG1–DIG4) |

## Opcional

| Componente | Para qué |
|:-----------|:---------|
| Resistencia 100 Ω | Más brillo (en vez de 150 Ω) |
| Transistor 2N2222 con aletas | Si usas corrientes altas |
| Tiras LED / disipador | Estética |

## Software (Mac)

| Herramienta | Para qué | Instalación |
|:------------|:---------|:------------|
| **Arduino IDE 2.x** | Cargar el firmware en el ESP32 | https://www.arduino.cc/en/software |
| **Core ESP32** | Soporte de la placa en el IDE | Gestor de placas → buscar `esp32` |
| **Python 3.9+** | Programa del Mac | `brew install python` |
| **python-tk** (opcional) | Interfaz gráfica | `brew install python-tk` |

## Resumen del coste aproximado

| Componente | Precio aprox. |
|:-----------|:-------------:|
| ESP32 DevKit | 5–8 € |
| Display 5641AS | 1–2 € |
| 4 × transistor | 0,5 € |
| Resistencias | 0,5 € |
| Protoboard + cables | 5 € |
| **Total** | **~12–16 €** |

> (Sin contar el cable USB, que suele venir con el ESP32.)
