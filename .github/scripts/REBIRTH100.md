# Marble 100 Rebirth · POCO F5 / Redmi Note 12 Turbo

Рабочий список. Для закрытия строки записать ревизию, проверку, результат и ограничения. Наличие опции в .config не доказывает, что драйвер активен. Замеры не проводились. Сравнивать 88, 92 и кандидата на одном устройстве, одинаковых прошивке, варианте ядра, яркости, температуре, сети и профиле. Сохранить исходные трассы локально. Повторить минимум три раза с чередованием версий.

## 93–98 · Подсистемы

- [ ] 01. WALT, EAS, PELT, uclamp, capacity и thermal pressure. Проверить wake affinity, размещение и очереди коротких задач, интерактивные приоритеты, RT throttling, наследование приоритета, hotplug, гистерезис, межкластерные миграции, PRIME и согласованность Core_CTL с CPUFreq. Сопоставить wakeup со switch и idle. Проверить потерю повторных запросов walt_halt в test100.py.
- [ ] 02. При 120 Гц интервал обновления 8,33 мс. Проследить IRQ касания, Android input, пробуждение, RenderThread, Binder, буферы, очередь GPU, fence, SurfaceFlinger и вывод. Раздельно считать опоздания приложения и композитора. Интервал обновления не равен полной задержке касания.
- [ ] 03. KGSL Dispatcher, GMU, preemption, ringbuffer, submission, переключение контекста, DMA fence, шина, LLCC, частоты при короткой нагрузке, idle timer и power collapse. Проверить освобождение ресурсов после анимации и восстановление после GPU fault.
- [ ] 04. MGLRU, ZRAM, zsmalloc, SLUB, CMA, DAMON, KSM, THP, kswapd, compaction, watermarks, PSI, page cache, DMA heap. Сопоставить reclaim, refault, задержки компрессии и LMKD при возврате в приложение с расширением памяти Xiaomi и без него.
- [ ] 05. RPMh, RSC, AOSS, SPM, PSCI, CPU и cluster collapse, genpd, runtime PM, clocks, regulators, interconnect, LLCC, self-refresh DDR, bus scaling, PMIC, s2idle. Сравнить residency и источники пробуждений при выключенном экране.
- [ ] 06. Hrtimer, timer wheel, NO_HZ_IDLE, broadcast и миграция таймеров, alarmtimer, отложенные таймеры, power-efficient workqueues, RCU offload и IRQ coalescing. Проверить периодический опрос порядка 5 мс во всех драйверах в простое. Не отключать обработчики по одному совпадению.
- [ ] 07. UFS host, WriteBooster, HPB при поддержке, Auto-Hibern8 и runtime suspend, SCSI, blk-mq, I/O scheduler, writeback, dirty pages, GC/checkpoint/discard F2FS, EROFS, fscrypt, readahead и фоновые записи. Проверить задержки при установке, распаковке и фоновой синхронизации Telegram. Сохранить шифрование.
- [ ] 08. WLAN CNSS2/QCA6490, power save, roaming, runtime suspend, aggregation, NAPI, GRO/GSO, TCP congestion, IPA, RMNET, QRTR, QMI, BLE и пакетные пробуждения и совместная работа Wi-Fi/BT. Повторить сон, переход между точками и BT-аудио под сетевой нагрузкой. Отдельно проверить очистку REO.
- [ ] 09. DSI clocks, DRM atomic, VRR/DFPS, VBlank/TE, AOD, HBM, DC dimming при поддержке, gamma, DBV, ESD, команды и смену режимов обеих панелей. Goodix SPI, частота опроса, IRQ, жесты, пробуждение, питание, зарядка. Проверить ложные касания, восстановление контроллера и синхронизацию с дисплеем. Для цели 1000 нит сверить таблицы панели, HBM и заводские ограничения. Физическую яркость измерять прибором.
- [ ] 10. Нагрев TikTok. Проверить VIDC/Venus, HEVC/VP9/HDR, частоты, буферы, аппаратное масштабирование, DDR и кэш. Сравнить один ролик, быстрые смены, паузу и выход. Проверить перекрытие сессий и удержание turbo после закрытия при одновременной нагрузке WLAN и GPU.
- [ ] 11. Qualcomm charger, fuel gauge, BMS, PMIC GLINK, USB PD, температура разъёма, подключение, опрос, отложенные задачи, процент заряда и пробуждения после отключения. Сохранить штатные пределы тока, напряжения и температуры.
- [ ] 12. Камера, ISP PM и DMA после закрытия, audio DSP, LPASS, SoundWire, BT-аудио, наушники, микрофон, вибро, NFC, отпечаток, приближение, ALS, гироскоп, акселерометр, sensor DSP и USB. Проверить повторное открытие, suspend и возврат счётчиков питания.

## 99–100 · Интеграция

- [ ] 13. Один DTBO. Сверить DTS и результат наложения на DTB, OPP, idle и exit latency, GPU BCL, DDR/interconnect, тайминги, AOD/HBM/gamma, IRQ и питание тача, cooling maps, trips, hysteresis, phandle, GPIO, clocks, regulators, UFS/USB, камера, звук, сенсоры, CMA и ramoops. Не смешивать изменения mapping с несовместимым mtdoops.
- [ ] 14. boot, vendor_boot, vendor_dlkm, dtbo, при наличии init_boot, ramdisk, bootconfig, fstab, first-stage init, modules.dep/load, порядок, дубли, время инициализации, pstore при зависании. По 441 модулю и 86 ранних на вариант, KMI, CRC, vermagic, подписи, размеры, AVB, оба слота, backup, отказ до записи, откат. HyperOS 3/4, меню RU/EN/ZH, Skyward OTA4 и OTG.
- [ ] 15. Собственная адаптация CPU/GPU/DDR и накопителя по длительности и загрузке, Smart Idle, Adaptive I/O, учёт кадров и нагрева, память по объёму ОЗУ 8/12/16 ГБ. Различать владельцев частотных, PM QoS и bandwidth запросов. Проверять освобождение при ошибке и отмене. Для сна связать устройство, драйвер и таймер. Предусмотреть отключаемую трассировку кадров. Без постоянного сервиса, разгона и изменения защит.
- [ ] 16. Отдельные диагностические конфигурации KASAN, KCSAN, UBSAN, KFENCE, Lockdep. Sparse, Coccinelle, Clang Static Analyzer, KUnit, ftrace, Perfetto и kselftest. Не переносить тяжёлую диагностику в пользовательские сборки.
- [ ] 17. AMD178B 264c5ec, tgiraud2007, Evolution X, Android Common Kernel, stable 6.6, Qualcomm CodeLinaro, LineageOS и поддерживаемые SM8450/SM7475. Проверять API, зависимости, Clang, ThinLTO, CFI, ABI и HyperOS. Только выборочные переносы из других веток. Результаты сравнения исходников хранить отдельно от результатов выполнения.

## 18. Внутренние этапы одной ветки

| Этап | Результат |
|---|---|
| 93 | Аудит старых исправлений и регрессий относительно 88 и 92 |
| 94 | Планировщик, CPU и Binder |
| 95 | RAM, ZRAM и накопитель |
| 96 | GPU, дисплей и сенсор |
| 97 | Автономность, сон и термоуправление |
| 98 | Мультимедиа, сеть и периферия |
| 99 | DTBO, DTB, vendor_boot и установщик |
| 100 | Интеграция, тесты и один тестовый ZIP с выбором Nova или Rootless |

## Измерения

marble100.pbtxt предназначен для однократной записи через Perfetto. На тестовом устройстве с разрешённым ADB выполнить с компьютера из каталога scripts

```sh
adb shell perfetto --txt -c - -o /data/misc/perfetto-traces/m100.pftrace < marble100.pbtxt
adb pull /data/misc/perfetto-traces/m100.pftrace .
trace_processor_shell m100.pftrace -q marble100.sql
```

От начала записи оставить 5 секунд покоя, затем 15 секунд прокрутки, 5 секунд паузы и 10 секунд после выхода. Проверить наличие событий и потери буферов. Пустые выборки означают отсутствие данных. Для длительного сна провести отдельный тест без USB и активной трассировки, сравнить Batterystats, wakeup sources и Qualcomm sleep stats до и после. Не публиковать сырые трассы с именами приложений.
