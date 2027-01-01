from pathlib import Path
import hashlib,zipfile,zlib,json,io,sys
from guards import release_inputs,paired_modules
sha=lambda b:hashlib.sha256(b).hexdigest()
rows=[s.split('|') for s in Path('scope.tsv').read_text().splitlines()]
if len(rows)!=40 or len({r[0] for r in rows})!=40:raise ValueError('Scope')
evidence={}
for v in ['nova','rootless']:
 with zipfile.ZipFile(sys.argv[1]) as z, zipfile.ZipFile(sys.argv[2]+'/build108-'+v+'.zip') as src:
    release_inputs(z)
    k=z.read('kernels/'+v)
    if k!=src.read('marble/artifacts/Image'):raise ValueError(v)
    cfg=zlib.decompress(k[k.index(b'IKCFG_ST')+8:],31).decode().splitlines()
    if ('CONFIG_KSU=y' in cfg)!=(v=='nova'):raise ValueError('KernelSU')
    symbols={line.split()[-1] for line in src.read('marble/artifacts/System.map').decode().splitlines() if line.strip()}
    layout=json.loads(z.read(f'payload/{v}/module-layout.json'))
    modules={n.rsplit('/',1)[-1] for n in layout['vendor_dlkm'] if n.endswith('.ko')}
    prefix=f'payload/{v}/'
    with zipfile.ZipFile(io.BytesIO(z.read(prefix+'components.zip'))) as c:
        paired_modules(c,json.loads(c.read('recipe.json')),layout)
        for name,record in layout['vendor_dlkm'].items():
            if not name.endswith('.ko'):continue
            data=c.read('files/'+record['sha256'])
            if sha(data)!=record['sha256'] or b'vermagic=6.6.167-4k-marble-r1 ' not in data or not data.endswith(b'~Module signature appended~\n'):raise ValueError(name)
    for title,spec,_ in rows:
        for item in spec.split():
            if item.startswith('!'):continue
            if item.startswith('@'):ok=item[1:] in symbols
            elif item.endswith('.ko'):ok=item in modules
            else:ok='CONFIG_'+item+('' if '=' in item else '=y') in cfg
            if not ok:raise ValueError((v,title,item))
    evidence[v]=sha(k)
print(evidence)
notes={
'!dtbo':'SHA-256 6209014a53b734ef… сверена с версией 110',
'!boot':'Android boot v4, перенос ramdisk, сохранение слота',
'!linux':'Linux 6.6.167-4k-marble-r1 в vermagic всех модулей',
'!panels':'DTB для обоих профилей совпадает, разбор DT в сборке 110 для 36 02 0a и 36 0d 0b',
'!late':'441 файл, хеши содержимого и метки подписей',
'!early':'86 ранних модулей, сверены длины и соответствие основному комплекту',
'!image':'Образы совпадают побайтно с результатом компиляции 108',
'!ota':'snapshot_idle, контроль слота и адресов разделов до записи',
'!rollback':'Резервный ZIP для семи разделов, повторная сверка SHA-256 перед записью',
'!ci':'Фиксация контрольных сумм исходного ZIP и наборов сборки, сверка публикации',
'!code':'Проверены точки изменения установщика, состав образов и связи модулей, синтаксис Python и shell'}
def label(x):
    if x.startswith('!'):return notes[x]
    if x.startswith('@'):return '`'+x[1:]+'()`'
    return '`'+('' if x.endswith('.ko') else 'CONFIG_')+x+'`'
report="""# Marble 110.1 · POCO F5 / Redmi Note 12 Turbo

Итоговый статический аудит 40 направлений. Перечень восстановлен по плану 106–110. Два упоминания DTBO разделены на целостность образа и совместимость с панелями. Последняя колонка перечисляет ограничения. Наличие драйвера, символа или настройки не доказывает результат на телефоне. Для этой версии не выполнялись испытания на устройстве, стендовые прогоны или длительная нагрузка.

## Изменения после 110

Установщик сверяет профили, DTBO, правила vendor и соответствие ранних драйверов комплекту vendor_dlkm. После создания ZIP отката показывает его SHA-256 и повторно читает файл перед записью. Новая проверка требует дополнительного чтения резервной копии. Ядра и драйверы сохранены из 108, бинарные библиотеки и Recovery из 110.

## Установка и восстановление

Требуются разблокированный загрузчик, доступ Recovery к /data и отсутствие активного OTA. Выбор кнопками громкости. Вверх выбирает Rootless, вниз Nova. На следующих экранах следуйте отдельным подсказкам. До записи скопируйте ZIP отката за пределы телефона, оставив оригинал на месте. При ошибке записи оставайтесь в Recovery. Восстанавливайте только копию этого устройства и слота. При AVB 0x1 поддерживается только известная конфигурация слота A с заменой ключа. Загрузчик может отклонить новый ключ. Полное дерево product не проверено. При поддерживаемых 0x2 и 0x3 сохраняется установленный vbmeta.

## Результаты для обеих сборок

| № | Направление | Данные сборки и код | Что не установлено |
|---|---|---|---|
"""
for i,(title,items,limit) in enumerate(rows,1):
    report+=f'| {i} | {title} | '+', '.join(map(label,items.split()))+f' | {limit} |\n'
report+='\n## SHA-256 ядер\n\n'+''.join(f'- {v} `{h}`\n' for v,h in evidence.items())
report+='\n[Исходная компиляция 108](https://github.com/ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6/actions/runs/53106633034) · [Упаковка 108](https://github.com/ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6/actions/runs/53113456746) · [Проверки базовой 110](https://github.com/ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6/actions/runs/53132250920)\n'
Path('MARBLE110.1.md').write_text(report)
