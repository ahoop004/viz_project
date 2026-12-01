import re
from html import escape

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHeaderView, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .data_processor import DERIVED, DERIVED_DESCRIPTIONS, KNOWN_VARIABLES
from .nhanes_loader import cache_codebook, load_catalog, xpt_path

ROLE = Qt.ItemDataRole.UserRole


class VariableTree(QWidget):
    def __init__(self, data_dir):
        super().__init__()
        self.data_dir = data_dir
        self.rows, self.datasets = [], {}
        self.items, self.branches, self.descriptions = {}, {}, {}
        self.overrides, self.unavailable = {}, {}

        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search variables or datasets")
        layout.addWidget(self.search)
        self.cached_only = QCheckBox("Cached only")
        layout.addWidget(self.cached_only)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["NHANES 2021–2023", "Status"])
        self.tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tree)

        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.RichText)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.details.linkActivated.connect(self.open_codebook)
        layout.addWidget(self.details)

        self.type_override = QComboBox()
        self.type_override.setAccessibleName("Variable type override")
        self.type_override.setToolTip("Override the provisional type, then apply the selection.")
        self.type_override.addItems(["Auto", "Numerical", "Ordinal", "Categorical", "Identifier"])
        self.type_override.currentIndexChanged.connect(self.set_override)
        layout.addWidget(self.type_override)

        buttons = QHBoxLayout()
        self.apply_button = QPushButton("Apply selection")
        refresh = QPushButton("Refresh catalog")
        refresh.clicked.connect(lambda: self.refresh(True))
        buttons.addWidget(self.apply_button)
        buttons.addWidget(refresh)
        layout.addLayout(buttons)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.message)

        self.search.textChanged.connect(self.filter_tree)
        self.cached_only.toggled.connect(self.filter_tree)
        self.tree.currentItemChanged.connect(self.show_details)
        self.refresh(False)

    def checked(self):
        return [key for key, item in self.items.items() if item.checkState(0) == Qt.CheckState.Checked]

    def refresh(self, refresh):
        checked = set(self.checked()) if self.items else set(KNOWN_VARIABLES)
        current = self.tree.currentItem()
        current_key = current.data(0, ROLE) if current else None
        try:
            self.rows, self.datasets = load_catalog(self.data_dir, refresh)
        except (OSError, ValueError, KeyError) as exc:
            self.message.setText(f"Could not load CDC catalog: {exc}")
            if self.items:
                return
        else:
            self.message.clear()

        self.tree.clear()
        self.items, self.branches, self.descriptions = {}, {}, {}
        components = {}
        records = {(row["dataset"], row["code"]): row for row in self.rows}
        for key, variable in KNOWN_VARIABLES.items():
            dataset, code = key
            component = DERIVED if dataset == DERIVED else "Demographics" if dataset == "DEMO_L" else "Examination"
            records.setdefault(key, {
                "dataset": dataset, "code": code, "component": component, "title": dataset,
                "description": DERIVED_DESCRIPTIONS.get(code, variable["name"]), "access": "",
            })

        for key, row in sorted(records.items(), key=lambda entry: (
            entry[1]["component"], entry[0][0], entry[0][1]
        )):
            dataset, code = key
            component = row["component"]
            if component not in components:
                components[component] = self.branch(self.tree, component)
            parent = components[component]
            if dataset != DERIVED:
                if dataset not in self.branches:
                    title = self.datasets.get(dataset, row)["title"]
                    item = self.branch(parent, f"{dataset} · {title}")
                    item.setData(0, ROLE, dataset)
                    self.branches[dataset] = item
                parent = self.branches[dataset]
            description = row["description"]
            label = KNOWN_VARIABLES[key]["name"] if dataset == DERIVED else description
            item = QTreeWidgetItem(parent, [f"{code} · {label}"])
            item.setData(0, ROLE, key)
            item.setToolTip(0, description)
            item.setCheckState(0, Qt.CheckState.Checked if key in checked else Qt.CheckState.Unchecked)
            self.items[key], self.descriptions[key] = item, description

        for dataset in self.datasets.keys() - self.branches.keys():
            title = self.datasets[dataset]["title"]
            component = "Dietary" if title.startswith("Dietary") else "Other datasets"
            if component not in components:
                components[component] = self.branch(self.tree, component)
            item = self.branch(components[component], f"{dataset} · {title}")
            item.setData(0, ROLE, dataset)
            self.branches[dataset] = item

        self.tree.sortItems(0, Qt.SortOrder.AscendingOrder)
        self.update_statuses()
        current = self.branches.get(current_key) if isinstance(current_key, str) else self.items.get(current_key)
        self.tree.setCurrentItem(current)
        self.show_details(self.tree.currentItem())

    def branch(self, parent, label):
        item = QTreeWidgetItem(parent, [label])
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        item.setToolTip(0, label)
        return item

    def update_statuses(self):
        self.local = {dataset for dataset in self.branches if xpt_path(self.data_dir, dataset).exists()}
        for dataset, item in self.branches.items():
            location = "Local" if dataset in self.local else "Remote"
            availability = location
            if dataset in self.unavailable:
                availability = "No join"
            elif not self.datasets.get(dataset, {}).get("download_url") and dataset not in self.local:
                availability = "Unavailable"
            elif not item.childCount():
                availability = "Reference"
            item.setText(1, availability)
            detail = f"{location} · {availability}" if location != availability else location
            item.setToolTip(1, self.unavailable.get(dataset, detail))
        self.filter_tree()

    def filter_tree(self):
        query = self.search.text().strip().casefold()

        def match(item, ancestor_match=False):
            key = item.data(0, ROLE)
            if isinstance(key, str) and self.cached_only.isChecked() and key not in self.local:
                item.setHidden(True)
                return False
            hit = ancestor_match or query in item.text(0).casefold()
            children = [match(item.child(i), hit) for i in range(item.childCount())]
            visible = any(children) if children else hit
            item.setHidden(not visible)
            if query and visible and children:
                item.setExpanded(True)
            return visible

        for index in range(self.tree.topLevelItemCount()):
            match(self.tree.topLevelItem(index))

    def variable_type(self, key):
        if key in KNOWN_VARIABLES:
            known = KNOWN_VARIABLES[key]
            return known["type"], known["unit"]
        description = self.descriptions[key]
        match = re.search(r"\(([^()]{1,24})\)\.?$", description)
        unit = match[1] if match else ""
        measured = re.fullmatch(
            r"(?:%|cm|mm|kg|gm|mg|mcg|kcal|mmHg|fL|pg|kPa|[\wµ]+/(?:[dmunµ]?[Ll]|[kK]?g|m)|\d+ cells?/[uµ]L)",
            unit,
        )
        inferred = "identifier" if key[1] == "SEQN" else "numerical" if measured else "categorical"
        return self.overrides.get(key, inferred), unit if measured else ""

    def show_details(self, item, previous=None):
        key = item.data(0, ROLE) if item else None
        is_variable = isinstance(key, tuple)
        self.type_override.setEnabled(is_variable and key not in KNOWN_VARIABLES)
        if key is None:
            self.details.clear()
            return
        if is_variable:
            dataset, code = key
            source = dataset
            if dataset == DERIVED:
                source = "BMX_L" if code.startswith("WaistTo") else "BPXO_L"
            inferred, _ = self.variable_type(key)
            with QSignalBlocker(self.type_override):
                self.type_override.setItemText(0, f"Auto ({inferred})" if key not in self.overrides else "Auto")
                index = self.type_override.findText(self.overrides[key].title()) if key in self.overrides else 0
                self.type_override.setCurrentIndex(index)
            description = f"<b>{escape(code)}</b> {escape(self.descriptions[key])}"
        else:
            dataset = source = key
            description = escape(item.text(0))
        link = self.datasets.get(source, {}).get("codebook_url")
        if link:
            description += f'<br><a href="{escape(link, quote=True)}">CDC codebook</a>'
        if dataset in self.unavailable:
            description += f"<br>{escape(self.unavailable[dataset])}"
        elif dataset != DERIVED and dataset not in self.local and not link:
            description += "<br>No public XPT download."
        self.details.setText(description)

    def set_override(self, index):
        key = self.tree.currentItem().data(0, ROLE)
        if index:
            self.overrides[key] = self.type_override.currentText().lower()
        else:
            self.overrides.pop(key, None)
        self.show_details(self.tree.currentItem())

    def open_codebook(self, url):
        try:
            path = cache_codebook(self.data_dir, url)
        except OSError as exc:
            self.message.setText(f"Could not load CDC codebook: {exc}")
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))
