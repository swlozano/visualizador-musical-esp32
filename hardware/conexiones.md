# Conexiones reales — Visualizador musical (ESP32 + 74HC595 + 5641AS)

> Este documento refleja **el montaje real** (verificado funcionando).
> Los segmentos NO van directos al ESP32: van por un **74HC595**.

## 1. El display 5641AS

Display de **4 dígitos, 0.56", cátodo común, 12 pines, multiplexado**.
Los 8 segmentos están compartidos y cada dígito tiene su **común**.

| Pin | Función | Pin | Función |
|:---:|:--------|:---:|:--------|
| **1** | Segmento **E** | **7** | Segmento **B** |
| **2** | Segmento **D** | **8** | **DIG3** (común 3) |
| **3** | **DP** (punto) | **9** | **DIG2** (común 2) |
| **4** | Segmento **C** | **10** | Segmento **F** |
| **5** | Segmento **G** | **11** | Segmento **A** |
| **6** | **DIG4** (común 4) | **12** | **DIG1** (común 1) |

---

## 2. Segmentos — por el 74HC595

El ESP32 solo usa **3 pines** para los 8 segmentos (registro de desplazamiento).

| 74HC595 pin | Nombre | Va a | GPIO ESP32 |
|:-----------:|:-------|:-----|:----------:|
| **12** | ST_CP (latch) | ESP32 | **19** |
| **11** | SH_CP (clock) | ESP32 | **21** |
| **14** | DS (data) | ESP32 | **18** |
| **16** | VCC | 3V3 | — |
| **10** | MR (reset) | 3V3 | — |
| **8** | GND | GND | — |
| **13** | OE (enable) | GND | — |

### Salidas del 74HC595 → segmentos

| Salida | Display pin | Segmento | Resistencia |
|:------:|:-----------:|:--------:|:-----------:|
| **Q0** (15) | 11 | **a** | 330 Ω |
| **Q1** (1) | 7 | **b** | 330 Ω |
| **Q2** (2) | 4 | **c** | 330 Ω |
| **Q3** (3) | 2 | **d** | 330 Ω |
| **Q4** (4) | 1 | **e** | 330 Ω |
| **Q5** (5) | 10 | **f** | 330 Ω |
| **Q6** (6) | 5 | **g** | 330 Ω |
| **Q7** (7) | 3 | **dp** | 330 Ω |

> En el firmware, la máscara de segmentos usa: `bit0=a, bit1=b, bit2=c, bit3=d,
> bit4=e, bit5=f, bit6=g, bit7=dp`, y se envía con `shiftOut(DS, SH_CP, MSBFIRST, mascara)`.

---

## 3. Dígitos — por transistores NPN

| Dígito | Display pin | Transistor | Resistencia base | GPIO ESP32 |
|:------:|:-----------:|:----------:|:----------------:|:----------:|
| DIG1 | **12** | Q1 (NPN) | **4,7 kΩ** | **13** |
| DIG2 | **9** | Q2 (NPN) | **4,7 kΩ** | **12** |
| DIG3 | **8** | Q3 (NPN) | **4,7 kΩ** | **14** |
| DIG4 | **6** | Q4 (NPN) | **4,7 kΩ** | **27** |

```
GPIO 13 ──[4,7kΩ]── B  Q1  C ──> pin 12 (DIG1)     E ── GND
GPIO 12 ──[4,7kΩ]── B  Q2  C ──> pin  9 (DIG2)     E ── GND
GPIO 14 ──[4,7kΩ]── B  Q3  C ──> pin  8 (DIG3)     E ── GND
GPIO 27 ──[4,7kΩ]── B  Q4  C ──> pin  6 (DIG4)     E ── GND
```

**Los 4 emisores van al GND del ESP32.**

### ⚠️ Recomendación sobre la resistencia de base

Con **4,7 kΩ**:
```
Ib = (3.3 − 0.7) / 4700 ≈ 0.55 mA
Ic necesario (con el "8"): 8 × (3.3 − 1.8)/330 ≈ 36 mA
Ib necesario para saturar (hFE=100): 36/100 = 0.36 mA
```

Está **al límite** → puede verse algo tenue.

| Resistencia base | Resultado |
|:----------------:|:----------|
| **1 kΩ** | ✅ recomendado, brillo máximo |
| 2,2 kΩ | ✅ buen compromiso |
| 4,7 kΩ | ⚠️ funciona pero puede quedar tenue |

---

## 4. Resumen de pines del ESP32 usados

| GPIO | Uso |
|:----:|:----|
| 18 | 74HC595 · DS (datos) |
| 21 | 74HC595 · SH_CP (reloj) |
| 19 | 74HC595 · ST_CP (latch) |
| 13 | dígito 1 (base Q1) |
| 12 | dígito 2 (base Q2) |
| 14 | dígito 3 (base Q3) |
| 27 | dígito 4 (base Q4) |

**Total: solo 7 GPIOs** (3 para los segmentos + 4 para los dígitos).

---

## 5. Cómo funciona el multiplexado

El 5641AS no puede mostrar 4 dígitos distintos a la vez (comparten segmentos).
El firmware:

1. Apaga todos los dígitos.
2. Envía la máscara de segmentos al 74HC595 y la fija con el latch.
3. Enciende **solo** el dígito que toca (GPIO en HIGH → transistor conduce → común a GND).
4. Repite con el siguiente dígito cada ~2.5 ms → **~100 refrescos por segundo**.

La vista no lo nota y ve los 4 dígitos encendidos a la vez.
