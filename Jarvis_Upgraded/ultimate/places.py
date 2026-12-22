"""Inspect, replace and remove approved local mappings."""
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (QWidget,QFormLayout,QLineEdit,QPushButton,QComboBox,QSpinBox,QHBoxLayout,QCheckBox,
                             QListWidget,QFileDialog,QInputDialog,QLabel)
from core import profiles,places
from memory import config_manager as cfg


def add(tabs,pool):
    pane=QWidget()
    tabs.addTab(pane,"Places")
    form=QFormLayout(pane)
    note=QLabel("Chrome profiles · Assign a name such as college. Set positions from 1, or leave all at 0 to ask when order is unknown.")
    note.setWordWrap(True)
    form.addRow(note)
    data=cfg.get_pref("browser_profiles",{}) or {}
    current=data.get("chrome",{})
    aliases=current.get("aliases",{})
    order=current.get("order",[])
    fields={}
    default=QComboBox()
    default.addItem("Browser preference","")
    for folder,title in profiles.labels("chrome"):
        if folder in fields:
            continue
        line=QHBoxLayout()
        label=title[:19]+" · "+folder
        default.addItem(label,folder)
        alias=QLineEdit(", ".join(k for k,v in aliases.items() if v==folder))
        alias.setPlaceholderText("Aliases separated by commas")
        place=QSpinBox()
        place.setRange(0,99)
        place.setValue(order.index(folder)+1 if folder in order else 0)
        line.addWidget(alias)
        line.addWidget(place)
        form.addRow(label,line)
        fields[folder]=(alias,place)
    default.setCurrentIndex(max(0,default.findData(current.get("default",""))))
    form.addRow("Default profile",default)
    folders=dict(cfg.get_pref("desktop_folders",{}))
    items=QListWidget()
    items.setMaximumHeight(86)
    form.addRow("Local folders",items)
    def refresh():
        items.clear()
        items.addItems([a+" folder · "+v for a,v in folders.items()])
    refresh()
    def add_folder():
        name,ok=QInputDialog.getText(pane,"New or replacement folder","Name, for example coding")
        if not ok:
            return
        name=places.name(name.strip().removesuffix(" folder")+" folder")
        if name:
            path=QFileDialog.getExistingDirectory(pane,"Choose the folder to remember")
            if path:
                folders[name]=path
                refresh()
    def remove():
        if items.currentRow()>=0:
            folders.pop(list(folders)[items.currentRow()])
            refresh()
    buttons=QHBoxLayout()
    for title,fn in [("Map folder",add_folder),("Forget selected",remove)]:
        b=QPushButton(title)
        b.clicked.connect(fn)
        buttons.addWidget(b)
    form.addRow(buttons)
    drives=QCheckBox("Also index all fixed drives after restart")
    drives.setChecked(cfg.get_pref("index_fixed_drives",False) is True)
    form.addRow("Search scope",drives)
    form.addRow(QLabel("By default, file search indexes common user folders and mapped folders."))
    query=QLineEdit()
    query.setPlaceholderText("Saved mappings, installed apps and skills")
    run=QPushButton("Look up")
    results=QListWidget()
    results.setMaximumHeight(110)
    timer=QTimer(pane)
    def lookup():
        if not query.text().strip() or timer.isActive():
            return
        job=pool.submit(places.search,query.text().strip())
        def poll():
            if job.done():
                timer.stop()
                timer.timeout.disconnect(poll)
                results.clear()
                results.addItems(job.result() or ["No matches"] if not job.exception() else ["Index unavailable"])
        timer.timeout.connect(poll)
        timer.start(150)
    run.clicked.connect(lookup)
    form.addRow(run,query)
    form.addRow(results)
    def save():
        positions={}
        mapping={}
        for folder,(edit,number) in fields.items():
            for word in edit.text().casefold().split(","):
                key=word.strip()
                if key:
                    if key in mapping or key in profiles.ORDINALS:
                        raise ValueError("Use a unique non-ordinal name for each alias.")
                    mapping[key]=folder
            if number.value():
                if number.value() in positions:
                    raise ValueError("Use each profile position once.")
                positions[number.value()]=folder
        if sorted(positions)!=list(range(1,len(positions)+1)):
            raise ValueError("Start with 1 and leave no gaps.")
        if fields:
            chrome=dict(current,aliases=mapping,default=default.currentData(),order=[positions[i] for i in sorted(positions)])
            cfg.save_pref("browser_profiles",{**data,"chrome":chrome})
        cfg.save_pref("desktop_folders",folders)
        cfg.save_pref("index_fixed_drives",drives.isChecked())
    return save
