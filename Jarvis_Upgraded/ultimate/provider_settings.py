"""Settings for the shared router. Never display a saved credential."""
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (QWidget,QFormLayout,QLineEdit,QComboBox,QLabel,QPushButton,
                             QSpinBox,QCheckBox,QHBoxLayout)
from core import provider_policy as policy, llm_router
from memory import config_manager as cfg


def add(tabs,pool):
    options=policy.settings()
    root=QWidget()
    form=QFormLayout(root)
    tabs.addTab(root,"Models")
    provider=QComboBox()
    provider.addItems(sorted(llm_router.KNOWN))
    provider.setCurrentText("openai")
    key=QLineEdit()
    key.setEchoMode(QLineEdit.EchoMode.Password)
    key.setPlaceholderText("Blank uses your saved key")
    check=QPushButton("Check catalogue")
    line=QHBoxLayout()
    for item in (provider,key,check):
        line.addWidget(item)
    form.addRow(line)
    status=QLabel("Check to load candidate models. This sends only your credential.")
    status.setWordWrap(True)
    form.addRow(status)
    boxes={}
    pending={}
    vault=set(options.get("vault",[]))
    from core.local_dictation import installed
    defaults={"dictation":"Whisper · local" if installed() else "Windows · local","synthesis":"Windows · local"}
    for role,label in policy.ROLES.items():
        box=QComboBox()
        box.setMaximumWidth(370)
        box.addItem(defaults.get(role,"Existing routing"),{})
        if route:=options["routes"].get(role):
            box.addItem(route["provider"]+" / "+route["model"],route)
            box.setCurrentIndex(1)
        if role not in ("dictation","synthesis","live"):
            box.addItem("Local only · Ollama",dict(provider="local",model=""))
        form.addRow(label,box)
        boxes[role]=box
    timer=QTimer(root)
    def start():
        name=provider.currentText()
        value=cfg.clean_key(key.text())
        key.clear()
        check.setEnabled(False)
        status.setText("Checking…")
        job=pool.submit(policy.catalog,name,value)
        def finish():
            if not job.done():
                return
            timer.stop()
            timer.timeout.disconnect(finish)
            check.setEnabled(True)
            try:
                found=job.result()
            except Exception as exc:
                status.setText(str(exc) if type(exc) is ValueError else "Catalogue unavailable. Check your connection.")
                return
            if value and found:
                pending[name]=value
            for model,roles in sorted(found.items()):
                for role in roles:
                    box=boxes[role]
                    title=name+" / "+model
                    if box.findText(title)<0:
                        box.addItem(title,dict(provider=name,model=model))
            status.setText(f"{name} · {len(found)} candidates. Generation and credits untested."+
                           (" Save will protect the new key on this Windows account." if name in pending else ""))
        timer.timeout.connect(finish)
        timer.start(100)
    check.clicked.connect(start)
    limit=QSpinBox()
    limit.setRange(-1,1000000)
    limit.setSpecialValueText("Unlimited")
    limit.setValue(options["limit"])
    form.addRow(f"Routed cloud calls per day ({policy.quota()} used)",limit)
    timeout=QSpinBox()
    timeout.setRange(2,180)
    timeout.setValue(options["timeout"])
    form.addRow("Timeout in seconds",timeout)
    fallback=QCheckBox("Use local models when offline")
    fallback.setChecked(options["offline"])
    form.addRow(fallback)
    note=QLabel("Cloud choices send the relevant text, final audio or image to that provider. Voice sessions count once per connection. This is a request limit, not a billing cap. Restart after changing Live.")
    note.setWordWrap(True)
    form.addRow(note)
    def save():
        from integrations.credential_vault import CredentialVault
        for name,value in pending.items():
            CredentialVault().put("ai-"+name,{"key":value})
            vault.add(name)
        routes={k:b.currentData() for k,b in boxes.items() if b.currentData()}
        cfg.save_pref("desktop_providers",dict(routes=routes,limit=limit.value(),timeout=timeout.value(),
                                               vault=sorted(vault),offline=fallback.isChecked()))
        llm_router.reset_health()
    return save
