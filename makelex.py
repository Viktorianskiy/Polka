from lxml import etree as et
import json,re
d={}
for _,el in et.iterparse('dictionary/eng-rus/eng-rus.tei',events=['end'],tag='{*}entry',resolve_entities=False):
    key=(el.findtext('.//{*}orth') or '').lower()
    values=d.setdefault(key,[])
    for item in el.findall('.//{*}cit[@type="trans"]/{*}quote'):
        val=''.join(item.itertext()).replace('\u0301','').strip()
        if re.search('[а-яё]',val.lower()) and val not in values:values.append(val)
    el.clear()
d={k:v[:6] for k,v in d.items() if k and v}
with open('words.json','w',encoding='utf8') as f:json.dump(d,f,ensure_ascii=False)
print(len(d))

