# Marble 110.1 · POCO F5 / Redmi Note 12 Turbo

Итоговый статический аудит 40 направлений. Перечень восстановлен по плану 106–110. Два упоминания DTBO разделены на целостность образа и совместимость с панелями. Последняя колонка перечисляет ограничения. Наличие драйвера, символа или настройки не доказывает результат на телефоне. Для этой версии не выполнялись испытания на устройстве, стендовые прогоны или длительная нагрузка.

## Изменения после 110

Установщик сверяет профили, DTBO, правила vendor и соответствие ранних драйверов комплекту vendor_dlkm. После создания ZIP отката показывает его SHA-256 и повторно читает файл перед записью. Новая проверка требует дополнительного чтения резервной копии. Ядра и драйверы сохранены из 108, бинарные библиотеки и Recovery из 110.

## Установка и восстановление

Требуются разблокированный загрузчик, доступ Recovery к /data и отсутствие активного OTA. Выбор кнопками громкости. Вверх выбирает Rootless, вниз Nova. На следующих экранах следуйте отдельным подсказкам. До записи скопируйте ZIP отката за пределы телефона, оставив оригинал на месте. При ошибке записи оставайтесь в Recovery. Восстанавливайте только копию этого устройства и слота. При AVB 0x1 поддерживается только известная конфигурация слота A с заменой ключа. Загрузчик может отклонить новый ключ. Полное дерево product не проверено. При поддерживаемых 0x2 и 0x3 сохраняется установленный vbmeta.

## Результаты для обеих сборок

| № | Направление | Данные сборки и код | Что не установлено |
|---|---|---|---|
| 1 | CPU и планировщик | `sched-walt.ko`, `qcom-cpufreq-hw.ko`, `CONFIG_PREEMPT`, `CONFIG_UCLAMP_TASK` | Миграции потоков и время на PRIME |
| 2 | Плавность 120 Гц | `msm_drm.ko`, `CONFIG_SYNC_FILE`, `CONFIG_TRACEPOINTS` | Пропуски кадров и p95/p99 |
| 3 | GPU | `msm_kgsl.ko`, `governor_msm_adreno_tz.ko` | Переход GMU в простой |
| 4 | Оперативная память | `CONFIG_LRU_GEN_ENABLED`, `CONFIG_MEMCG`, `CONFIG_PSI`, `zram.ko` | Перезапуски приложений на 8 и 12 ГБ |
| 5 | Автономность | `CONFIG_SUSPEND`, `CONFIG_CPU_IDLE`, `qcom_lpm.ko`, `qcom_cpuss_sleep_stats.ko` | Доля сна и расход за ночь |
| 6 | Таймеры | `CONFIG_HIGH_RES_TIMERS`, `CONFIG_NO_HZ_IDLE`, `hrtimer_start_range_ns()` | Причины фоновых пробуждений |
| 7 | Накопитель | `ufs-qcom.ko`, `CONFIG_SCSI_UFS_CRYPTO`, `blk_mq_submit_bio()` | Задержки записи и выход из сна |
| 8 | Связь | `qca_cld3_qca6490.ko`, `btqca.ko`, `rmnet_core.ko` | Связь после сна, Wi-Fi и Bluetooth |
| 9 | Экран и тач | `xiaomi_touch.ko`, `goodix_ts.ko`, `msm_drm.ko` | Яркость в нитах и первое касание |
| 10 | TikTok | `msm_video.ko`, `msm_kgsl.ko`, `mi_thermal_interface.ko` | Температура при просмотре видео |
| 11 | Аккумулятор | `qti_battery_charger_main.ko`, `CONFIG_THERMAL` | Нагрев и скорость зарядки |
| 12 | Периферия | `camera.ko`, `nfc.ko`, `sensors_ssc.ko`, `lpass_cdc_dlkm.ko` | Камера, NFC, датчики и звук |
| 13 | DTBO, образ | SHA-256 6209014a53b734ef… сверена с версией 110 | Работа наложения на устройстве |
| 14 | Загрузка | Android boot v4, перенос ramdisk, сохранение слота, `CONFIG_PSTORE_RAM` | Старт конкретного порта и Android |
| 15 | Адаптивное ускорение | `sched-walt.ko`, `CONFIG_CPU_FREQ_STAT`, `CONFIG_HZ=250` | Отклик на серии касаний |
| 16 | Диагностика | `CONFIG_FTRACE`, `CONFIG_PERF_EVENTS`, `CONFIG_PSTORE_CONSOLE`, `CONFIG_IKCONFIG_PROC` | Доступность журналов в прошивке |
| 17 | Обновление базы | Linux 6.6.167-4k-marble-r1 в vermagic всех модулей, `CONFIG_MODVERSIONS` | Регрессии на конкретной прошивке |
| 18 | DTBO, панели | DTB для обоих профилей совпадает, разбор DT в сборке 110 для 36 02 0a и 36 0d 0b | Обе панели, AOD и переключение частоты |
| 19 | vendor_dlkm | 441 файл, хеши содержимого и метки подписей, `CONFIG_EROFS_FS_ZIP_DEFLATE`, `CONFIG_EROFS_FS_ZIP_LZMA` | Вместимость раздела на каждом порте |
| 20 | vendor_boot | 86 ранних модулей, сверены длины и соответствие основному комплекту | Загрузка ранних драйверов |
| 21 | boot.img | Образы совпадают побайтно с результатом компиляции 108 | Принятие образа загрузчиком |
| 22 | Binder IPC | `CONFIG_ANDROID_BINDER_IPC`, `CONFIG_ANDROID_BINDERFS`, `binder_transaction()` | Задержки транзакций |
| 23 | Пропускная способность памяти | `bwmon.ko`, `icc-rpmh.ko`, `CONFIG_INTERCONNECT` | Пропускная способность под нагрузкой |
| 24 | Аппаратные прерывания | `qcom-pdc.ko`, `CONFIG_IRQ_TIME_ACCOUNTING`, `CONFIG_GENERIC_IRQ_MIGRATION` | Распределение прерываний по ядрам |
| 25 | Workqueue | `queue_work_on()`, `wq_worker_sleeping()` | Задержка выполнения и фоновые очереди |
| 26 | Android Power HAL | `CONFIG_ENERGY_MODEL`, `CONFIG_UCLAMP_TASK_GROUP`, `cpu_latency_qos_update_request()` | Реакция HAL конкретного ROM на подсказки |
| 27 | Компилятор и оптимизация | `CONFIG_LTO_CLANG_THIN`, `CONFIG_CFI_CLANG` | Вклад в скорость и энергопотребление |
| 28 | Совместимость Android | `CONFIG_ANDROID_VENDOR_HOOKS`, `CONFIG_ANDROID_KABI_RESERVE`, `CONFIG_SECURITY_SELINUX` | HyperOS 3/4 и сторонние порты |
| 29 | Virtual A/B и OTA | snapshot_idle, контроль слота и адресов разделов до записи | Реальное обновление, слияние снимков |
| 30 | Защита от бутлупов | Резервный ZIP для семи разделов, повторная сверка SHA-256 перед записью | Загрузка и реальный откат |
| 31 | USB и контроллер питания | `CONFIG_USB_DWC3_DUAL_ROLE`, `CONFIG_USB_ROLE_SWITCH`, `CONFIG_USB_HID`, `dwc3-msm.ko`, `ucsi_qti_glink.ko`, `qti_pmic_glink.ko` | Мышь и накопитель в Recovery |
| 32 | Аппаратное декодирование | `msm_video.ko`, `videocc-waipio.ko` | Использование декодера приложениями |
| 33 | Игровая производительность | `CONFIG_SCHED_THERMAL_PRESSURE`, `CONFIG_CPU_FREQ_THERMAL`, `msm_kgsl.ko` | FPS, троттлинг, температура |
| 34 | Долговременная стабильность | `CONFIG_LOCKUP_DETECTOR`, `CONFIG_RCU_STALL_COMMON`, `CONFIG_PSTORE` | Прогон 24–72 ч исключён из выпуска |
| 35 | Автоматический контроль качества | Фиксация контрольных сумм исходного ZIP и наборов сборки, сверка публикации, `CONFIG_MODULE_SIG_ALL`, `CONFIG_MODULE_SIG_SHA256` | Поведение драйверов при загрузке |
| 36 | SMMU и IOMMU | `CONFIG_ARM_SMMU=m`, `CONFIG_IOMMU_SUPPORT`, `arm_smmu.ko` | Ошибки отображения памяти |
| 37 | DMA-BUF | `CONFIG_DMABUF_HEAPS`, `CONFIG_DMABUF_SYSFS_STATS`, `qcom_dma_heaps.ko`, `dma_buf_attach()` | Утечки и задержки буферов |
| 38 | Android Freezer | `CONFIG_CGROUP_FREEZER`, `CONFIG_SUSPEND_FREEZER`, `try_to_freeze_tasks()` | Ошибки заморозки процессов |
| 39 | RCU и блокировки | `CONFIG_PREEMPT_RCU`, `CONFIG_MUTEX_SPIN_ON_OWNER`, `synchronize_rcu()` | Зависания и конкуренция под нагрузкой |
| 40 | Аудит кода Marble | Проверены точки изменения установщика, состав образов и связи модулей, синтаксис Python и shell | Полная ручная ревизия дерева Linux и сторонних драйверов |

## SHA-256 ядер

- nova `aae794ba2281e18f83dd6594972569f2d2a5d887c476a3b7496a1dfd172fd52b`
- rootless `9d7310edcb036a69e54473368f1337029c7aa0c96b43cd522b23c8b22d3e2e88`

[Исходная компиляция 108](https://github.com/ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6/actions/runs/53106633034) · [Упаковка 108](https://github.com/ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6/actions/runs/53113456746) · [Проверки базовой 110](https://github.com/ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6/actions/runs/53132250920)
