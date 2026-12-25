from pathlib import Path
import re,functools,json,unicodedata
HERE=Path(__file__).parent
@functools.lru_cache(maxsize=1)
def model():
    import ctranslate2,sentencepiece
    folder=HERE/'translate-en_ru-1_9'
    return sentencepiece.SentencePieceProcessor(model_proto=(folder/'sentencepiece.model').read_bytes()),ctranslate2.Translator(str(folder/'model'),device='cpu',compute_type='int8',intra_threads=4)
@functools.lru_cache(maxsize=1)
def words():
    data=json.loads((HERE/'words.json').read_text('utf8'))
    common={'hello':'привет','world':'мир','how are you':'как дела','good morning':'доброе утро','good evening':'добрый вечер','thank you':'спасибо','thank you very much':'большое спасибо','nice to meet you':'приятно познакомиться','i am':'я','you are':'вы','in order to':'чтобы','file':'файл','open':'открыть','save':'сохранить','document':'документ','please':'пожалуйста','translate':'перевести','is':'есть','i':'я','you':'вы','to':'к','a':'','an':'','the':'','my':'мой','and':'и','this':'этот','your':'ваш','we':'мы','it':'это','for':'для','with':'с','in':'в','on':'на','of':'','day':'день','from':'из','hi':'привет','cat':'кот','dog':'собака'}
    for key,value in common.items():data[key]=list(dict.fromkeys([value]+data.get(key,[])))
    return data
def literal(s):
    lookup=words();s=s.strip()
    if s.lower() in lookup and len(s.split())<=2:return ', '.join(filter(None,lookup[s.lower()]))
    parts=re.findall(r"[A-Za-z]+(?:['’][a-z]+)?|\s+|.",s);out=[];i=0
    while i<len(parts):
        if not re.match('[A-Za-z]',parts[i]):out.append(parts[i]);i+=1;continue
        for n in (7,5,3,1):
            if i+n>len(parts):continue
            key=''.join(parts[i:i+n]).lower().replace('’',"'")
            if key in lookup:break
        else:n=1
        val=lookup.get(key,[None])[0]
        if val is None:
            for ending,add in [('ies','y'),('ing',''),('ing','e'),('ed',''),('ed','e'),('es',''),('s','')]:
                if key.endswith(ending) and key[:-len(ending)]+add in lookup:
                    val=lookup[key[:-len(ending)]+add][0];break
        if val is None:val=parts[i]
        if parts[i][0].isupper():val=val[:1].upper()+val[1:]
        out.append(val);i+=n
    return re.sub(' +',' ',''.join(out)).strip()
def translate(s,neural,stop,report):
    if not neural:return '\n'.join(literal(line) for line in s.split('\n'))
    sp,translator=model();out=[];lines=s.split('\n')
    for num,line in enumerate(lines,1):
        if stop():raise InterruptedError
        report(f'Перевожу строку {num} из {len(lines)}')
        if not re.search('[a-zA-Z]',line):out.append(line);continue
        parts=[]
        for sentence in re.split(r'(?<=[.!?])\s+',line.strip()):
            toks=sp.encode(sentence,out_type=str)
            while toks:
                if stop():raise InterruptedError
                count=min(190,len(toks))
                if count<len(toks):
                    count=next((i for i in range(count,110,-1) if toks[i].startswith('▁')),count)
                res=translator.translate_batch([toks[:count]],beam_size=4,max_decoding_length=420,repetition_penalty=1.05)
                parts.append(sp.decode(res[0].hypotheses[0]));toks=toks[count:]
        out.append(' '.join(parts))
    return '\n'.join(out)
