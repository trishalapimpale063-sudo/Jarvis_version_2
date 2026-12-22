"""Inspect real command and PRIME project states without simulating progress."""
from time import monotonic
from PyQt6.QtWidgets import (QDialog,QListWidget,QListWidgetItem,QPlainTextEdit,QPushButton,
                             QHBoxLayout,QVBoxLayout)
from PyQt6.QtCore import Qt,QTimer

class Jobs(QDialog):
    def __init__(self,desk):
        from core.prime.projects import projects
        super().__init__(desk.ui._win)
        self.desk=desk
        self.host=projects()
        self.resize(620,480)
        self.setWindowTitle("JARVIS · Background tasks")
        col=QVBoxLayout(self)
        self.rows=QListWidget()
        self.rows.currentItemChanged.connect(self.describe)
        self.info=QPlainTextEdit(readOnly=True)
        col.addWidget(self.rows)
        col.addWidget(self.info)
        buttons=QHBoxLayout()
        for title,func in [("Cancel selected",self.cancel),("Resume interrupted project",self.resume),
                           ("Clear bar history",self.clear)]:
            b=QPushButton(title)
            b.clicked.connect(func)
            buttons.addWidget(b)
        col.addLayout(buttons)
        self.timer=QTimer(self,interval=1000)
        self.timer.timeout.connect(self.refresh)
        self.finished.connect(lambda *_:self.timer.stop())

    def clear(self):
        self.desk.history.clear()
        self.refresh()

    def showEvent(self,event):
        super().showEvent(event)
        self.refresh()
        self.timer.start()

    def selected(self):
        item=self.rows.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else ("","")

    def refresh(self):
        old=self.selected()
        rows=[]
        for key,(start,status) in self.desk.operations.items():
            rows.append(("bar",key,f"Bar · {key[:6]} · {int(monotonic()-start)} s · {status[:120]}"))
        for row in self.host.list()[:25]:
            rows.append(("project",row["id"],"PRIME · "+row["status"]+" · "+row["objective"][:85]))
        for key,text in reversed(self.desk.history):
            rows.append(("history",key,"Bar · "+key[:6]+" · "+text[:90]))
        self.rows.blockSignals(True)
        self.rows.clear()
        cursor=0
        for i,(kind,key,line) in enumerate(rows):
            item=QListWidgetItem(line)
            item.setData(Qt.ItemDataRole.UserRole,(kind,key))
            self.rows.addItem(item)
            if (kind,key)==old:
                cursor=i
        self.rows.setCurrentRow(cursor)
        self.rows.blockSignals(False)
        self.describe()

    def describe(self,*args):
        kind,key=self.selected()
        if kind=="project":
            text=self.host.describe(key)
        elif kind=="history":
            text=dict(self.desk.history).get(key,"")
        elif kind=="bar":
            text=self.desk.operations.get(key,(0,"Finished"))[1]
        else:
            text="No background tasks."
        if text!=self.info.toPlainText():
            self.info.setPlainText(text)

    def cancel(self):
        kind,key=self.selected()
        if kind=="project":
            self.host.cancel(key)
        if kind=="bar" and key in self.desk.jobs:
            self.desk.jobs[key].set()
        self.refresh()

    def resume(self):
        kind,key=self.selected()
        if kind=="project":
            try:
                self.host.resume(key)
            except ValueError as exc:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.information(self,"Cannot resume",str(exc))
            self.refresh()
