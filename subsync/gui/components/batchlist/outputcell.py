from .cell import BaseCell
from subsync.gui import errorwin
from subsync.gui.outpatternwin import OutputPatternWin
from subsync.synchro import OutputFile
from subsync.settings import settings
from subsync import error, utils
import wx
import os


class OutputDragMixin:
    activeDrag = None

    def bindOutputDrag(self):
        self.outputPress = None
        self.outputDragActive = False
        for obj in self.objects():
            obj.Bind(wx.EVT_LEFT_DOWN, self.onOutputDown)
        self.Bind(wx.EVT_MOTION, self.onOutputMotion)
        self.Bind(wx.EVT_LEFT_UP, self.onOutputUp)
        self.Bind(wx.EVT_MOUSE_CAPTURE_LOST, self.onOutputCaptureLost)
        self.dragTimer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.onDragTimer, self.dragTimer)

    def onOutputDown(self, event):
        if not self.visible or event.ControlDown() or event.ShiftDown():
            event.Skip()
            return
        if wx.Window.GetCapture() is not None:
            event.Skip()
            return
        self.outputPress = event.GetEventObject().ClientToScreen(event.GetPosition())
        self.outputDragActive = False
        self.CaptureMouse()
        if isinstance(self, OutputEditCell):
            self.onLeftDown(event)

    def onOutputMotion(self, event):
        if self.outputPress is None or not event.LeftIsDown():
            event.Skip()
            return
        point = self.ClientToScreen(event.GetPosition())
        if not self.outputDragActive and max(abs(point.x - self.outputPress.x),
                abs(point.y - self.outputPress.y)) >= 5:
            self.outputDragActive = True
            OutputDragMixin.activeDrag = self
            self.parent.beginOutputDrag(self)
        if self.outputDragActive:
            self.parent.showOutputDropPreview(self, point)

    def onOutputUp(self, event):
        if self.outputPress is None:
            event.Skip()
            return
        self.endOutputDrag(self.ClientToScreen(event.GetPosition()), event)

    def endOutputDrag(self, point, event=None):
        active = self.outputDragActive
        self.outputPress = None
        self.outputDragActive = False
        try:
            if active:
                self.parent.finishOutputDrag(self, point)
            elif event is not None and isinstance(self, OutputEditCell):
                self.onLeftUp(event)
        finally:
            self.dragTimer.Stop()
            OutputDragMixin.activeDrag = None
            self.parent.clearOutputDropPreview()
            if self.HasCapture():
                self.ReleaseMouse()

    def onOutputCaptureLost(self, event):
        if self.outputDragActive:
            # GTK can revoke capture when an embedded list row is inserted.
            # Keep the gesture alive until the physical button is released.
            self.dragTimer.Start(30)
        else:
            self.outputPress = None

    def onDragTimer(self, event):
        if not self.outputDragActive:
            self.dragTimer.Stop()
            return
        state = wx.GetMouseState()
        point = wx.Point(state.GetX(), state.GetY())
        if state.LeftIsDown():
            self.parent.showOutputDropPreview(self, point)
        else:
            self.endOutputDrag(point)



class OutputEditCell(OutputDragMixin, BaseCell):
    def __init__(self, parent, item=None, sub=None, ref=None, path=None, selected=False):
        super().__init__(parent)
        self.item = item or OutputFile(path)

        self.setStatusIcon(wx.ART_FOLDER)
        self.setState(sub, ref, path, selected=selected)
        self.setInteractive()
        self.bindOutputDrag()

    def setState(self, sub, ref, path=None, selected=False):
        if path is not None:
            self.item.path = path

        if sub is not None and ref is not None:
            path = self.item.getPath(sub, ref)
            self.m_textName.SetLabel(os.path.basename(path))
            self.m_textDetails.SetLabel(os.path.dirname(path))

        self.select(selected, force=not self.visible)
        self.show(sub is not None and ref is not None)
        self.Layout()
        self.parent.updateEvent.emit()

    def select(self, selected=True, force=False):
        if super().select(selected) or force:
            if self.selected:
                self.setIcon('selected-file')
            else:
                self.setIcon('subtitle-file')

    def show(self, show=True):
        self.m_bitmapStatus.Show(show)
        super().show(show)

    def isFile(self):
        return True

    def showPropsWin(self):
        self.parent.clearSelection(exclude=[ self ])
        self.parent.setPickedCell(self)
        self.select()

        with OutputPatternWin(self, self.item.path) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                pattern = dlg.getPattern()
                self.item.path = pattern
                self.parent.outPattern = pattern
                self.parent.updateOutputs()
                settings().set(batchOutPattern=pattern)

    def onLeftDClick(self, event):
        if self.visible:
            self.showPropsWin()
        else:
            event.Skip()


class OutputSyncCell(OutputDragMixin, BaseCell):
    def __init__(self, parent, item, sub, ref):
        super().__init__(parent)
        self.item = item
        self.status = None
        self.success = None
        self.errors = error.ErrorsCollector()
        self.ended = False

        self.setIcon('subtitle-file')
        self.m_textName.SetLabel(os.path.basename(item.getPath(sub, ref)))
        self.setDescription(_('queued...'))
        self.setStatusIcon('wait')
        self.m_bitmapStatus.Show()

        self.show()
        self.select(False)

        # Reserve the same height for every synchronization row before the
        # list installs its item windows; updates never change row height.
        textSizer = self.m_textName.GetContainingSizer()
        self.metricLabels = []
        for label in ('—', _('Correlation: —  |  Points: —'),
                      _('Max. change: —  |  Time: —')):
            control = wx.StaticText(self, label=label, style=wx.ST_ELLIPSIZE_END)
            if not self.metricLabels:
                font = control.GetFont()
                font.SetPointSize(font.GetPointSize() + 2)
                font.SetWeight(wx.FONTWEIGHT_BOLD)
                control.SetFont(font)
            control.SetMinSize((1, control.GetBestSize().height))
            textSizer.Add(control, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 5)
            self.metricLabels.append(control)
        self.GetSizer().Fit(self)
        self.Layout()
        self.m_textErrors.Bind(wx.EVT_LEFT_UP, self.onErrorsClick)
        self.bindOutputDrag()

    def setDescription(self, description, icon=None, status=None):
        self.m_textDetails.SetLabel(description)

    def setMetrics(self, status, elapsed=None):
        values = ('—', '—', '—', '—') if status is None else (
            str(status.formula), '{:.2f}%'.format(100 * status.factor),
            str(status.points), utils.timeStampFractionFmt(status.maxChange))
        formula, correlation, points, change = values
        duration = utils.timeStampFmt(elapsed) if elapsed is not None else '—'
        lines = (formula,
                 _('Correlation: {}  |  Points: {}').format(correlation, points),
                 _('Max. change: {}  |  Time: {}').format(change, duration))
        for control, text in zip(self.metricLabels, lines):
            control.SetLabel(text)
            control.SetToolTip(text)
        self.Layout()

    def jobStart(self):
        self.setDescription('initializing...')
        self.setStatusIcon('run')

    def update(self, status):
        if self.status is None or status.points != self.status.points:
            self.setDescription(_('synchronizing'), status=status)
        self.status = status

    def jobEnd(self, status, result):
        self.status = status or self.status
        self.success = result.success
        self.ended = True

        if result.path:
            self.m_textName.SetLabel(os.path.basename(result.path))

        if result.success:
            self.setDescription(_('done'), status=self.status)
            self.setStatusIcon(wx.ART_TICK_MARK)

        else:
            if self.errors:
                self.setStatusIcon(wx.ART_ERROR)
            elif result.terminated:
                self.setStatusIcon('wait')
            else:
                self.setStatusIcon(wx.ART_CROSS_MARK)

            if result.terminated:
                self.setDescription(_('terminated'), status=self.status)
            else:
                self.setDescription(_('couldn\'t synchronize'), status=self.status)

    def addError(self, source, error):
        if not self.errors:
            self.m_textErrors.Show()
            self.Layout()
        msg = errorwin.syncErrorToString(source, error)
        self.errors.add(msg, source, error)

    def onErrorsClick(self, event):
        if self.errors:
            errorwin.showErrorDetailsDlg(self, self.errors.getDetails(), _('Error'))
