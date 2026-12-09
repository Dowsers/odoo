# -*- coding: utf-8 -*-
"""PDF rendering of the document of an interview.

The layout follows the document template of the company: a dark blue cover page with the title in
white capitals and the logo, then pages with a short header, a confidentiality footer, section
titles underlined by a short rule and tables with a light blue heading.

The pages are drawn with ReportLab, not with the HTML report engine: as the Docker image installs
it, that engine repeats neither header nor footer and cannot number the pages.

``render_document`` takes a plain description of the document and knows nothing about the models::

    {
        'title': "Annual Appraisal 2026",        # cover, header and properties of the file
        'subject': "Name of the employee",       # cover and header
        'cover_lines': ["Interview of ..."],     # small lines under the title of the cover
        'confidentiality': ["Strictly confidential", "Distribution prohibited"],
        'footer': "Strictly confidential. ...",  # every page but the cover
        'company': "Company name",               # header, and cover when there is no logo
        'logo': b'...' or None,                  # image of the logo
        'sections': [{'title': "...", 'blocks': [...]}],
    }

A block is one of::

    ('fields', title or None, [(label, value), ...])        labelled values
    ('table', title or None, [heading, ...], [[cell, ...]]) lines of a list
    ('signatures', [{'title': ..., 'rows': [(label, value)], 'signature': b'...' or None,
                     'note': line under the signature, or in its place, or None}, ...])
    ('empty', message)                                      section without content
"""
import io
import os
import re
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)
from reportlab.platypus.flowables import HRFlowable

# Colours of the template.
NAVY = colors.HexColor('#1E2A6E')
TEXT = colors.HexColor('#111A5F')
MUTED = colors.HexColor('#6B7280')
HEADING_BACKGROUND = colors.HexColor('#E6F3FF')
BORDER = colors.HexColor('#D4DDEB')

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN_X = 20 * mm
MARGIN_TOP = 25 * mm
MARGIN_BOTTOM = 24 * mm
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN_X
LABEL_WIDTH = 52 * mm
HEADER_Y = PAGE_HEIGHT - 14 * mm
FOOTER_Y = 12 * mm
# A table cannot cut a line between two pages: a value longer than this many characters, or with
# more lines than this, leaves its table and runs as ordinary text.
LONG_TEXT = 900
LONG_LINES = 12
SHORT_BLOCK = 8  # lines

# The font of the template, where Debian and most distributions install it.
FONT_DIRECTORIES = (
    '/usr/share/fonts/truetype/dejavu',
    '/usr/share/fonts/dejavu',
    '/usr/share/fonts/TTF',
)
REGULAR_FONT, BOLD_FONT = 'AppraisalDocumentSans', 'AppraisalDocumentSans-Bold'
CONTROL_CHARACTERS = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')


def _fonts():
    """Names of the regular and bold fonts: DejaVu Sans when the system has it, Helvetica otherwise."""
    if REGULAR_FONT in pdfmetrics.getRegisteredFontNames():
        return REGULAR_FONT, BOLD_FONT
    for directory in FONT_DIRECTORIES:
        regular = os.path.join(directory, 'DejaVuSans.ttf')
        bold = os.path.join(directory, 'DejaVuSans-Bold.ttf')
        if os.path.isfile(regular) and os.path.isfile(bold):
            pdfmetrics.registerFont(TTFont(REGULAR_FONT, regular))
            pdfmetrics.registerFont(TTFont(BOLD_FONT, bold))
            return REGULAR_FONT, BOLD_FONT
    return 'Helvetica', 'Helvetica-Bold'


def _styles(regular, bold):
    text = ParagraphStyle('text', fontName=regular, fontSize=8.5, leading=11.5, textColor=TEXT)
    return {
        'text': text,
        'flow': ParagraphStyle('flow', parent=text, spaceAfter=4),
        'label': ParagraphStyle('label', parent=text, fontName=bold),
        'flow_label': ParagraphStyle('flow_label', parent=text, fontName=bold, spaceBefore=6, spaceAfter=3,
                                     keepWithNext=1),
        'cell': ParagraphStyle('cell', parent=text, fontSize=8, leading=10.5),
        'heading': ParagraphStyle('heading', parent=text, fontName=bold, fontSize=8, leading=10.5),
        'block': ParagraphStyle('block', parent=text, fontName=bold, fontSize=10.5, leading=14, textColor=NAVY,
                                spaceBefore=4, spaceAfter=4, keepWithNext=1),
        'section': ParagraphStyle('section', parent=text, fontName=bold, fontSize=16, leading=20, textColor=NAVY,
                                  keepWithNext=1),
        'muted': ParagraphStyle('muted', parent=text, textColor=MUTED),
    }


def _markup(text):
    """Plain text as a ReportLab paragraph: escaped, with its line breaks."""
    return escape(CONTROL_CHARACTERS.sub('', text or '')).replace('\n', '<br/>')


def _is_long(text):
    return len(text) > LONG_TEXT or text.count('\n') > LONG_LINES


def _rule():
    return HRFlowable(width='100%', thickness=0.5, color=BORDER, spaceBefore=4, spaceAfter=4)


def _fields_block(title, rows, styles):
    """Labelled values, one per line under an optional heading. A long value leaves the table."""
    flowables = []
    pending = []
    heading = [title]  # printed once, above the first table

    def flush():
        if not pending and heading[0] is None:
            return
        data, commands = [], [
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LINEABOVE', (0, 0), (-1, 0), 0.5, BORDER),
            ('LINEBELOW', (0, 0), (-1, -1), 0.5, BORDER),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]
        if heading[0] is not None:
            data.append([Paragraph(_markup(heading[0]), styles['heading']), ''])
            commands += [('SPAN', (0, 0), (-1, 0)), ('BACKGROUND', (0, 0), (-1, 0), HEADING_BACKGROUND)]
        data += [[Paragraph(_markup(label), styles['label']), Paragraph(_markup(value), styles['text'])]
                 for label, value in pending]
        table = Table(
            data, colWidths=[LABEL_WIDTH, CONTENT_WIDTH - LABEL_WIDTH], style=TableStyle(commands),
            repeatRows=1 if heading[0] is not None and pending else 0,
        )
        # A short block stays on one page, so that its heading never stands alone at the bottom.
        flowables.append(KeepTogether([table]) if len(data) <= SHORT_BLOCK else table)
        heading[0] = None
        del pending[:]

    for label, value in rows:
        if _is_long(value):
            flush()
            flowables.append(Paragraph(_markup(label), styles['flow_label']))
            flowables += [Paragraph(_markup(part), styles['flow']) for part in value.split('\n') if part.strip()]
            flowables.append(_rule())
        else:
            pending.append((label, value))
    flush()
    return flowables


def _column_widths(headings, rows, styles):
    """Give each column the width of its longest line when the page allows it; otherwise at least
    the width of its longest word, the columns with long texts sharing what is left."""
    padding = 10

    def width(text, style):
        return pdfmetrics.stringWidth(text, style.fontName, style.fontSize)

    minimum, wanted = [], []
    for index, heading in enumerate(headings):
        cells = [row[index] for row in rows]
        words = [width(word, styles['heading']) for word in heading.split()]
        words += [width(word, styles['cell']) for cell in cells for word in cell.split()]
        lines = [width(heading, styles['heading'])]
        lines += [width(line, styles['cell']) for cell in cells for line in cell.split('\n')]
        minimum.append(min(max(words, default=0) + padding, CONTENT_WIDTH / 3))
        wanted.append(max(lines) + padding)
    if sum(wanted) <= CONTENT_WIDTH:
        return [CONTENT_WIDTH * column / sum(wanted) for column in wanted]
    spare = CONTENT_WIDTH - sum(minimum)
    extra = [max(column - floor, 0) for column, floor in zip(wanted, minimum)]
    if spare <= 0 or not sum(extra):
        return [CONTENT_WIDTH * floor / sum(minimum) for floor in minimum]
    return [floor + spare * more / sum(extra) for floor, more in zip(minimum, extra)]


def _table_block(title, headings, rows, styles):
    """The lines of a list under their headings, repeated on every page the list runs over."""
    flowables = [Paragraph(_markup(title), styles['block'])] if title else []
    if any(_is_long(cell) for row in rows for cell in row):
        # One of the cells could be taller than a page: each line becomes labelled values.
        for row in rows:
            details = [(heading, cell) for heading, cell in zip(headings[1:], row[1:]) if cell]
            flowables += _fields_block(row[0], details, styles) + [Spacer(1, 6)]
        return flowables
    data = [[Paragraph(_markup(heading), styles['heading']) for heading in headings]]
    data += [[Paragraph(_markup(cell), styles['cell']) for cell in row] for row in rows]
    flowables.append(Table(data, colWidths=_column_widths(headings, rows, styles), repeatRows=1, style=TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BACKGROUND', (0, 0), (-1, 0), HEADING_BACKGROUND),
        ('LINEABOVE', (0, 0), (-1, 0), 0.5, BORDER),
        ('LINEBELOW', (0, 0), (-1, -1), 0.5, BORDER),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ])))
    return flowables


def _open_image(data):
    """The image behind ``data``, or None when it is not one that can be drawn."""
    if not data:
        return None
    try:
        image = PILImage.open(io.BytesIO(data))
        image.load()
    except (OSError, ValueError, SyntaxError):
        return None
    return image.convert('RGBA')


def _fit(image, max_width, max_height):
    ratio = min(max_width / image.width, max_height / image.height)
    return image.width * ratio, image.height * ratio


def _signatures_block(parties, styles):
    """One column per party: its acknowledgment, then its signature."""
    flowables = []
    width = CONTENT_WIDTH / len(parties)
    cells = []
    for party in parties:
        long_rows = [row for row in party['rows'] if _is_long(row[1])]
        if long_rows:
            flowables += _fields_block(party['title'], long_rows, styles) + [Spacer(1, 6)]
        cell = []
        for label, value in party['rows']:
            if not _is_long(value):
                cell += [Paragraph(_markup(label), styles['label']), Paragraph(_markup(value), styles['text']),
                         Spacer(1, 4)]
        image = _open_image(party.get('signature'))
        note = [Paragraph(_markup(party['note']), styles['muted'])] if party.get('note') else []
        if image:
            image_width, image_height = _fit(image, width - 12 * mm, 22 * mm)
            buffer = io.BytesIO()
            image.save(buffer, 'PNG')
            buffer.seek(0)
            cell += [Image(buffer, width=image_width, height=image_height, hAlign='LEFT'), Spacer(1, 3)] + note
        else:
            cell += note + [Spacer(1, 18 * mm if note else 22 * mm)]
        cells.append(cell)
    table = Table(
        [[Paragraph(_markup(party['title']), styles['heading']) for party in parties], cells],
        colWidths=[width] * len(parties),
        style=TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('BACKGROUND', (0, 0), (-1, 0), HEADING_BACKGROUND),
            ('BOX', (0, 0), (-1, -1), 0.5, BORDER),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]),
    )
    return flowables + [KeepTogether([table])]


def _block(block, styles):
    kind = block[0]
    if kind == 'fields':
        return _fields_block(block[1], block[2], styles)
    if kind == 'table':
        return _table_block(block[1], block[2], block[3], styles)
    if kind == 'signatures':
        return _signatures_block(block[1], styles)
    return [Paragraph(_markup(block[1]), styles['muted'])]


def _story(document, styles):
    story = [NextPageTemplate('content'), PageBreak()]
    for section in document['sections']:
        story += [
            CondPageBreak(45 * mm),
            Paragraph(_markup(section['title']), styles['section']),
            HRFlowable(width=14 * mm, thickness=1.2, color=NAVY, hAlign='LEFT', spaceBefore=3, spaceAfter=9),
        ]
        for block in section['blocks']:
            story += _block(block, styles) + [Spacer(1, 8)]
        story.append(Spacer(1, 8))
    return story


def _cover_logo(data):
    """The logo as the cover shows it, and whether it needs a white plate. A logo with a transparent
    background is turned white, like the one of the template; any other keeps its colours on a plate."""
    image = _open_image(data)
    if image is None:
        return None, False
    alpha = image.getchannel('A')
    if alpha.getextrema()[0] < 16:
        white = PILImage.new('RGBA', image.size, (255, 255, 255, 0))
        white.putalpha(alpha)
        return white, False
    return image.convert('RGB'), True


def _draw_cover(canv, document, fonts):
    bold = fonts[1]
    canv.saveState()
    canv.setFillColor(NAVY)
    canv.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, stroke=0, fill=1)

    canv.setFillColor(colors.white)
    y = PAGE_HEIGHT * 0.64
    for text in (document['title'], document['subject']):
        for line in simpleSplit((text or '').upper(), bold, 22, CONTENT_WIDTH - 20 * mm):
            canv.setFont(bold, 22)
            canv.drawString(MARGIN_X, y, line)
            y -= 30
    y -= 10
    canv.setFont(bold, 9)
    for group in (document['cover_lines'], document['confidentiality']):
        for line in group:
            canv.drawString(MARGIN_X, y, line)
            y -= 12
        y -= 10

    logo, on_plate = _cover_logo(document.get('logo'))
    if logo:
        width, height = _fit(logo, 0.25 * PAGE_WIDTH, 30 * mm)
        x = PAGE_WIDTH - MARGIN_X - width
        if on_plate:
            padding = 4 * mm
            canv.roundRect(x - padding, MARGIN_X - padding, width + 2 * padding, height + 2 * padding, 2 * mm,
                           stroke=0, fill=1)
        canv.drawImage(ImageReader(logo), x, MARGIN_X, width=width, height=height, mask='auto')
    elif document.get('company'):
        canv.setFont(bold, 16)
        canv.drawRightString(PAGE_WIDTH - MARGIN_X, MARGIN_X, document['company'])
    canv.restoreState()


class _DocumentCanvas(canvas.Canvas):
    """Canvas that draws the header and the footer once the number of pages is known."""

    def __init__(self, *args, document=None, fonts=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._document = document
        self._fonts = fonts
        self._page_states = []

    def showPage(self):
        self._page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._page_states) - 1  # the cover page is not counted
        for number, state in enumerate(self._page_states):
            self.__dict__.update(state)
            if number:
                self._draw_header_and_footer(number, total)
            super().showPage()
        super().save()

    def _clip(self, text, font, size, width):
        if pdfmetrics.stringWidth(text, font, size) <= width:
            return text
        while text and pdfmetrics.stringWidth(text + '…', font, size) > width:
            text = text[:-1]
        return text + '…'

    def _draw_header_and_footer(self, number, total):
        regular = self._fonts[0]
        document = self._document
        self.saveState()
        self.setFillColor(MUTED)
        self.setFont(regular, 7.5)
        company = document.get('company') or ''
        company_width = pdfmetrics.stringWidth(company, regular, 7.5)
        header = '%s — %s' % (document['title'], document['subject']) if document.get('subject') else document['title']
        self.drawString(MARGIN_X, HEADER_Y, self._clip(header, regular, 7.5, CONTENT_WIDTH - company_width - 8 * mm))
        self.drawRightString(PAGE_WIDTH - MARGIN_X, HEADER_Y, company)
        self.drawCentredString(PAGE_WIDTH / 2, FOOTER_Y, self._clip(document['footer'], regular, 7.5, CONTENT_WIDTH - 40 * mm))
        self.setFont(regular, 8.5)
        self.drawRightString(PAGE_WIDTH - MARGIN_X, FOOTER_Y, '%d / %d' % (number, total))
        self.restoreState()


def render_document(document):
    """Return the PDF file of the document, as bytes."""
    fonts = _fonts()
    buffer = io.BytesIO()
    template = BaseDocTemplate(
        buffer, pagesize=A4,
        leftMargin=MARGIN_X, rightMargin=MARGIN_X, topMargin=MARGIN_TOP, bottomMargin=MARGIN_BOTTOM,
        title=document['title'], author=document.get('company') or '', subject=document.get('subject') or '',
    )

    def frame():
        return Frame(
            MARGIN_X, MARGIN_BOTTOM, CONTENT_WIDTH, PAGE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM,
            leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
        )

    template.addPageTemplates([
        PageTemplate(id='cover', frames=[frame()], onPage=lambda canv, _template: _draw_cover(canv, document, fonts)),
        PageTemplate(id='content', frames=[frame()]),
    ])
    template.build(
        _story(document, _styles(*fonts)),
        canvasmaker=lambda *args, **kwargs: _DocumentCanvas(*args, document=document, fonts=fonts, **kwargs),
    )
    return buffer.getvalue()
