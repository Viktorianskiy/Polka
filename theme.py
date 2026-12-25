from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from PySide6.QtSvg import QSvgRenderer
STYLE="""
QWidget{font:10pt 'Segoe UI';color:#edf0fa;background:#13141c;selection-color:white;selection-background-color:#564691}
QLabel,QCheckBox,QTabWidget,QSplitter{background:transparent}
QFrame#rail{background:#191a25;border-right:1px solid #2b2c3b}
QLabel#brand{font:700 19pt 'Segoe UI';letter-spacing:-1px}
QLabel#section{font:600 8pt 'Segoe UI';letter-spacing:1.6px;color:#9799b3}
QLabel#heading{font:700 19pt 'Segoe UI';letter-spacing:-0.6px}
QLabel#title{font:600 13pt 'Segoe UI'}
QLabel#hint{color:#a1a5bd;font-size:9pt}
QLabel#badge{background:#19312f;color:#78dfbf;border-radius:13px;font:600 9pt 'Segoe UI';padding:5px 12px}
QPushButton,QLineEdit,QComboBox,QDateTimeEdit,QPlainTextEdit,QTableWidget,QListWidget{background:#20222f;border:1px solid #313344;border-radius:9px;padding:8px 10px}
QPushButton{font-weight:600;min-height:20px}
QPushButton:hover{background:#303246;border-color:#585877}
QPushButton:pressed{background:#41435b}
QPushButton#primary{background:#b4a0ff;color:#211744;border:0;padding:11px 14px}
QPushButton#primary:hover{background:#c9baff}
QPushButton#primary:pressed{background:#a38aef}
QPushButton:disabled,QDateTimeEdit:disabled{color:#74788f;background:#1a1b25;border-color:#272937}
QFrame#rail QPushButton{text-align:left;padding-left:13px}
QFrame#rail QPushButton#primary{text-align:center}
QFrame#rail QListWidget{background:transparent;border:none;outline:none;padding:0}
QListWidget::item{padding:12px 9px;border-radius:9px;margin:2px 0;color:#cbcee0}
QListWidget::item:hover{background:#242636}
QListWidget::item:selected{background:#343052;color:#d4caff}
QLineEdit#search{background:#20212f;border-radius:13px;font-size:11pt;padding-left:12px;min-height:34px}
QLineEdit:focus,QComboBox:focus,QDateTimeEdit:focus{border-color:#a690fa}
QComboBox::drop-down,QDateTimeEdit::drop-down{border:none;width:26px}
QComboBox::down-arrow,QDateTimeEdit::down-arrow{image:url(ARROW);width:12px;height:12px}
QCheckBox::indicator{width:15px;height:15px;border-radius:4px;background:#242636;border:1px solid #70748d}
QCheckBox::indicator:checked{background:#baa6ff;image:url(CHECK);border-color:#baa6ff}
QCheckBox::indicator:hover{border-color:#c3afff}
QComboBox,QDateTimeEdit{padding-right:20px}
QDateTimeEdit QLineEdit{padding:0;border:0}
QComboBox QAbstractItemView{background:#232534;outline:0}
QTableWidget{padding:0;outline:none;background:#191b26;alternate-background-color:#1c1e2a;border-color:#2b2d3e}
QTableWidget::item{padding:4px;border:0}
QTableWidget::item:selected{background:#383159;color:#f5f2ff}
QTableWidget::item:hover:!selected{background:#282a3c}
QHeaderView{background:#222431;border:0}
QHeaderView::section{background:#222431;color:#a8adc5;border:none;padding:11px 6px;font:600 9pt 'Segoe UI'}
QFrame#panel{background:#1b1d29;border:1px solid #303143;border-radius:14px}
QTabWidget::pane{border:0}
QTabBar::tab{padding:10px 15px;color:#a4a8c1;background:#1b1d29;font-weight:600}
QTabBar::tab:selected{border-bottom:2px solid #b7a2ff;color:#c3b3ff}
QPlainTextEdit{padding:14px;background:#14151e;border:1px solid #303143;font:11pt 'Segoe UI';color:#e1e2ed}
QSplitter::handle{background:transparent}
QScrollBar:vertical{background:transparent;width:9px}
QScrollBar:horizontal{background:transparent;height:9px}
QScrollBar::handle{background:#434660;border-radius:4px;min-height:24px;min-width:24px}
QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0}
QScrollBar::add-page,QScrollBar::sub-page{background:none}
"""
paths={
'cloud':'M6 18a5 5 0 0 1-1-10 7 7 0 0 1 13 2 4 4 0 0 1 0 8z',
'sliders':'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
'ai':'M10 3Q10 12 2 13Q10 13 10 22Q11 13 19 13Q10 12 10 3M19 2v6M16 5h6',
'plus':'M12 5v14M5 12h14',
'refresh':'M20 10a8 8 0 1 0-2 8M20 4v6h-6',
'pen':'M4 20l5-1L21 7l-4-4L5 15zM14 6l4 4',
'help':'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 10a3 3 0 1 1 5 2l-2 2M12 17v.1',
'search':'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
'drive':'M3 14l3-9h12l3 9v5H3zM3 14h18M6 16.5h1M10 16.5h1',
'grid':'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
'copy':'M9 9h11v12H9zM5 15H3V3h12v2',
'pdf':'M12 3v12M7 10l5 5 5-5M4 16v4h16v-4',
'key':'M14 10a5 5 0 1 0-2 2L5 19v2H2v-4l8-8',
'doc':'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6M9 16h4',
'photo':'M3 4h18v16H3zM4 18l6-6 3 3 3-4 5 6M8 8h.1',
}
def icon(key,color='#baadf6'):
    pix=QPixmap(56,56);pix.fill(Qt.transparent);p=QPainter(pix)
    QSvgRenderer(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{paths[key]}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'.encode()).render(p)
    p.end();return QIcon(pix)
def button(text,fn,primary=False):
    key={'Выбрать диски':'plus','Обновить индекс':'refresh','Название носителя':'pen','Как пользоваться':'help','Описание':'pen','Сохранить PDF':'pdf','Копировать путь':'copy','Доступ…':'key'}.get(text)
    b=QPushButton(('  ' if key else '')+text);b.clicked.connect(fn);b.setCursor(Qt.PointingHandCursor)
    if key:b.setIcon(icon(key,'#211744' if primary else '#b3b6ce'))
    if primary:b.setObjectName('primary')
    return b
class Cover(QWidget):
    def __init__(self,choose):
        super().__init__()
        layout=QVBoxLayout(self);layout.setAlignment(Qt.AlignCenter);layout.setSpacing(14)
        art=QLabel();art.setFixedSize(460,210)
        pix=QPixmap(920,420);pix.fill(Qt.transparent);p=QPainter(pix);p.scale(2,2);p.setRenderHint(QPainter.Antialiasing)
        halo=QRadialGradient(230,105,104);halo.setColorAt(0,QColor('#483d80'));halo.setColorAt(1,QColor(19,20,28,0))
        p.save();p.translate(230,0);p.scale(1.95,1);p.translate(-230,0);p.fillRect(0,0,460,210,halo);p.restore()
        p.setPen(QPen(QColor('#494167'),1,Qt.DashLine))
        p.drawEllipse(75,41,310,132)
        p.setPen(Qt.NoPen)
        for x,y,r,c in [(84,111,6,'#76e3c3'),(340,48,9,'#b7a0ff'),(129,43,4,'#e1b4ff'),(365,145,5,'#ffc386'),(108,158,3,'#b6adff')]:
            p.setBrush(QColor(c));p.drawPolygon(QPolygonF([QPointF(x+dx*r,y+dy*r) for dx,dy in [(0,-1.5),(.32,-.32),(1.2,0),(.32,.32),(0,1.5),(-.32,.32),(-1.2,0),(-.32,-.32)]]))
        p.setBrush(QColor('#7762de'));p.drawRoundedRect(151,70,158,107,13,13);p.drawRoundedRect(151,58,68,34,11,11)
        for x,y,a,c in [(177,60,-12,'#8de6d1'),(194,30,9,'#efebff')]:
            p.save();p.translate(x,y);p.rotate(a);p.setBrush(QColor(c));p.drawRoundedRect(0,0,92,115,8,8)
            p.setBrush(QColor('#a99be5'))
            for i,width in enumerate([26,59,46]):p.drawRoundedRect(14,15+i*12,width,5,2,2)
            p.restore()
        grad=QLinearGradient(170,90,255,190);grad.setColorAt(0,QColor('#cdbbff'));grad.setColorAt(1,QColor('#866bf2'))
        p.setBrush(grad);p.shear(-.12,0);p.drawRoundedRect(172,91,160,91,13,13)
        p.setBrush(QColor('#efeaff'));p.drawRoundedRect(234,110,36,5,2,2);p.end();pix.setDevicePixelRatio(2);art.setPixmap(pix)
        layout.addWidget(art,0,Qt.AlignCenter)
        for s,role in [('Вся библиотека в одном месте','heading'),('Подключите диски и дайте имена флешкам.\nТекст и снимки останутся доступны даже без носителя.','hint')]:
            l=QLabel(s);l.setObjectName(role);l.setAlignment(Qt.AlignCenter);layout.addWidget(l)
        layout.addSpacing(6);layout.addWidget(button('Выбрать диски',choose,True),0,Qt.AlignCenter)


