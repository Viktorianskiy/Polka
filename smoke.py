def run():
    import core,app,tempfile,sys
    from pathlib import Path
    with tempfile.TemporaryDirectory() as t:
        p=Path(t);core.HOME=p/'cache'
        d=core.volume(p.anchor)[0]
        core.volume=lambda r:(d,'test')
        app.devices=lambda:{d:(t,'test')}
        w=app.Window();w.setAttribute(app.Qt.WA_DontShowOnScreen);w.show();app.QApplication.processEvents();w.grab().save('empty.png')
        w.c.execute('insert into drives values(?,?)',(d,'Синяя флешка'));w.c.commit()
        (p/'read.txt').write_text('Договор аренды квартиры',encoding='cp1251')
        (p/'scan.jpg').write_bytes(core.page_image('Договор аренды квартиры 2025'))
        core.Image.open(p/'scan.jpg').save(p/'scan.pdf')
        w.start([(d,t,'тест')])
        while w.worker:app.QApplication.processEvents()
        assert len(core.query(w.c,'найди договор аренды'))==3,[(x['name'],x['status']) for x in w.rows]
        app.devices=lambda:{}
        w.reload()
        assert 'отключён' in w.info.text()
        app.QFileDialog.getSaveFileName=lambda *args:(str(p/'out.pdf'),'')
        w.warn=lambda s:(_ for _ in ()).throw(Exception(s))
        w.export()
        with core.pdf.PdfDocument(str(p/'out.pdf')) as doc:Path('pdftext').write_text(repr(doc[0].get_textpage().get_text_bounded()),encoding='utf8')
        w.setAttribute(app.Qt.WA_DontShowOnScreen);w.show();app.QApplication.processEvents();w.grab().save(str(Path.cwd()/'screen.png'))
        assert w.c.execute('select count(*) from vectors').fetchone()[0]==3,w.status.text()
        (p/'01.txt').write_text('Стоматологическая клиника. Установлена пломба и проведено лечение кариеса.',encoding='utf8')
        (p/'02.txt').write_text('Сервисный центр. Замена тормозных колодок и моторного масла.',encoding='utf8')
        (p/'03.txt').write_text('Бронирование номера в отеле. Заезд с 14 часов.',encoding='utf8')
        w.start([(d,t,'тест')])
        while w.worker:app.QApplication.processEvents()
        w.search.setText('где я чинил машину');w.refresh()
        assert w.rows[0]['name']=='02.txt',[(f['name']) for f in w.rows]
        w.search.setText('что мне делали с зубами');w.refresh()
        assert w.rows[0]['name']=='01.txt',[f['name'] for f in w.rows]
        w.apply_style()
        import quick,bridge,secrets
        dlg=quick.Quick(w);dlg.setAttribute(app.Qt.WA_DontShowOnScreen);dlg.show();app.QApplication.processEvents();dlg.grab().save('connect.png');dlg.reject()
        secret=secrets.token_urlsafe(34);conf=p/'test.conf'
        bridge.init(conf,secret,lambda:False)
        bridge.run(conf,secret,['config','create','polka','local'],lambda:False,report=lambda msg:None)
        assert bridge.encrypted(conf)
        import studio_test
        studio_test.run(w,p)
        import features_test
        features_test.run(w,p)
        w.close()





