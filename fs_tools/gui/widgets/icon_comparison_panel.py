"""Panel comparing a detected icon with the template icons it could be."""

import logging
from typing import Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from foxhole_stockpiles.i18n import t
from fs_tools.gui.widgets.icon_comparison_card import IconComparisonCard
from fs_tools.models.debug_candidate import DebugCandidate
from fs_tools.models.detected_icon_info import DetectedIconInfo
from fs_tools.models.icon_template import IconTemplate

logger = logging.getLogger(__name__)

DEFAULT_PHASH_THRESHOLD: Final[int] = 15
DEFAULT_MAX_NCC_CANDIDATES: Final[int] = 50
_EMPTY_ICON_SIZE: Final[int] = 64


class IconComparisonPanel(QGroupBox):
    """Shows the detected icon, the match controls and the candidates by score."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize an empty panel.

        Args:
            parent (QWidget | None): Parent widget. Defaults to None.
        """
        super().__init__(parent)
        self.setFixedHeight(305)
        self._icon: DetectedIconInfo | None = None
        self._templates: list[IconTemplate] = []
        self.cards: list[IconComparisonCard] = []

        content = QWidget()
        self._layout = QHBoxLayout(content)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        # The controls stay while the cards around them change, so typing in them or
        # holding an arrow is not interrupted.
        self.phash_spinbox = self._build_spinbox(
            minimum=0, maximum=64, value=DEFAULT_PHASH_THRESHOLD
        )
        self.ncc_spinbox = self._build_spinbox(
            minimum=1, maximum=100, value=DEFAULT_MAX_NCC_CANDIDATES
        )
        self._controls = self._build_controls()
        self._layout.addWidget(self._controls)
        self._layout.addStretch()
        self._controls.setVisible(False)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        QVBoxLayout(self).addWidget(scroll)

    def _build_spinbox(self, minimum: int, maximum: int, value: int) -> QSpinBox:
        """Build one match control.

        Args:
            minimum (int): Its lowest value.
            maximum (int): Its highest value.
            value (int): Its initial value.

        Returns:
            QSpinBox: The control, which updates the candidates when it changes.
        """
        spinbox = QSpinBox()
        spinbox.setRange(minimum, maximum)
        spinbox.setValue(value)
        spinbox.setFixedWidth(80)
        spinbox.valueChanged.connect(self._refresh)
        return spinbox

    def _build_controls(self) -> QWidget:
        """Build the match controls and the line that ends them.

        Returns:
            QWidget: The controls.
        """
        fields = QVBoxLayout()
        fields.setContentsMargins(10, 5, 10, 5)
        fields.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for text, spinbox in (
            ("pHash threshold:", self.phash_spinbox),
            ("Max NCC candidates:", self.ncc_spinbox),
        ):
            label = QLabel(text)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            fields.addWidget(label)
            fields.addWidget(spinbox, alignment=Qt.AlignmentFlag.AlignCenter)

        separator = QWidget()
        separator.setFixedWidth(2)
        separator.setStyleSheet("background-color: palette(mid);")

        controls = QWidget()
        layout = QHBoxLayout(controls)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(fields)
        layout.addWidget(separator)
        return controls

    def retranslate(self) -> None:
        """Update all translatable strings."""
        self.setTitle(t("debug_viewer.icon_comparison"))
        self.setToolTip(t("debug_viewer.icon_comparison_tooltip"))

    def show_icon(self, icon: DetectedIconInfo, templates: list[IconTemplate]) -> None:
        """Compare an icon with its candidates.

        Args:
            icon (DetectedIconInfo): The detected icon.
            templates (list[IconTemplate]): The templates of the resolution of the screenshot.
        """
        self._icon = icon
        self._templates = templates
        self._refresh()

    def clear(self) -> None:
        """Show nothing."""
        self._icon = None
        self._templates = []
        self._refresh()

    def _candidates(self, icon: DetectedIconInfo) -> list[DebugCandidate]:
        """Choose the candidates the controls let in.

        The engine already compared them all and each one carries its distance, so
        changing the controls needs no new scan.

        Args:
            icon (DetectedIconInfo): The detected icon.

        Returns:
            list[DebugCandidate]: The closest ones by pHash, sorted by score.
        """
        near = [c for c in icon.candidates if c.phash_distance <= self.phash_spinbox.value()]
        closest = sorted(near, key=lambda c: c.phash_distance)[: self.ncc_spinbox.value()]
        return sorted(closest, key=lambda c: c.confidence, reverse=True)

    def _refresh(self) -> None:
        """Replace the cards with the ones of the current icon and controls."""
        for card in self.cards:
            self._layout.removeWidget(card)
            card.deleteLater()
        self.cards = []
        self._controls.setVisible(self._icon is not None)
        if self._icon is None:
            return

        size = self._templates[0].image.shape[0] if self._templates else _EMPTY_ICON_SIZE
        candidates = self._candidates(self._icon)
        detected = IconComparisonCard(
            image=self._icon.icon_image,
            label=t("debug_viewer.detected"),
            sublabel=candidates[0].code if candidates else self._icon.code,
            ncc_score=None,
            target_size=size,
        )
        self._layout.insertWidget(0, detected)
        self.cards = [detected, *self._add_candidates(candidates=candidates, size=size)]

    def _add_candidates(
        self, candidates: list[DebugCandidate], size: int
    ) -> list[IconComparisonCard]:
        """Add a card for each candidate whose template is in the database.

        Args:
            candidates (list[DebugCandidate]): The candidates, in order.
            size (int): The size of the templates.

        Returns:
            list[IconComparisonCard]: The cards added.
        """
        images = {(x.code, x.mod, x.crated, str(x.faction)): x.image for x in self._templates}
        cards = []
        for candidate in candidates:
            image = images.get((candidate.code, candidate.mod, candidate.crated, candidate.faction))
            if image is None:
                logger.debug("No template image for candidate %s/%s", candidate.mod, candidate.code)
                continue
            card = IconComparisonCard(
                image=image,
                label=candidate.mod,
                sublabel=candidate.code,
                ncc_score=candidate.confidence,
                target_size=size,
            )
            # Before the stretch that ends the row.
            self._layout.insertWidget(self._layout.count() - 1, card)
            cards.append(card)
        return cards
