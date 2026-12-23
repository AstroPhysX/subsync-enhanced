import subsync.gui.layout.batchwin
from subsync.gui.aboutwin import AboutWin
from subsync.gui.langwin import LanguagesWin
import os
from subsync.gui.busydlg import BusyDlg
from subsync.gui.suspendlock import SuspendBlocker
from subsync.gui.components import assetsdlg, filedlg, filedrop
from subsync.gui.components.thread import gui_thread
from subsync.gui.components.batchlist import BatchList
from subsync.gui.components.batchlist.drop import DropRunning
from subsync.error import Error
from subsync.synchro.input import LinkedRef
from subsync.gui.components.update import update_lock
from subsync.gui.errorwin import error_dlg, showExceptionDlg
from subsync.synchro import SyncController, SyncTaskList, SyncJobResult
from subsync.settings import settings
from subsync import img, validator, utils
from subsync.data.filetypes import subtitleWildcard, videoWildcard
from subsync.data import descriptions
import wx
import time

import logging
logger = logging.getLogger(__name__)


class BatchWin(subsync.gui.layout.batchwin.BatchWin):
    def __init__(self, parent, tasks=None):
        super().__init__(parent)
        img.setWinIcon(self)

        self.m_buttonMaxDistInfo.message = descriptions.maxDistInfo
        self.m_buttonEffortInfo.message = descriptions.effortInfo

        self.m_sliderMaxDist.SetValue(int(settings().windowSize / 60))
        self.m_sliderEffort.SetValue(int(settings().minEffort * 100))
        self.onSliderMaxDistScroll(None)
        self.onSliderEffortScroll(None)

        # workaround for truncated texts
        self.m_textMaxDist.SetMinSize(wx.Size(int(self.m_textMaxDist.GetSize().width * 1.1), -1))
        self.m_textEffort.SetMinSize(wx.Size(int(self.m_textEffort.GetSize().width * 1.1), -1))

        panel = self.m_panelProgress
        # Use a modal chooser instead of a transient GTK dropdown in batch mode.
        self.m_choiceLang.Hide()
        self.m_buttonLanguage = wx.Button(self.m_panelSettings, label=_('Select language…'))
        self.m_choiceLang.GetContainingSizer().Replace(self.m_choiceLang, self.m_buttonLanguage)
        self.m_buttonLanguage.Disable()
        self.m_buttonLanguage.Bind(wx.EVT_BUTTON, self.m_items.onMenuLanguageClick)

        actions = wx.WrapSizer(wx.HORIZONTAL)
        currentActions = self.m_buttonStop.GetContainingSizer()
        self.m_addRunning = wx.Button(panel, label=_("Add tasks…"))
        actions.Add(self.m_addRunning, 0, wx.ALL, 4)
        self.m_addRunning.Bind(wx.EVT_BUTTON, self.addRunningTasks)
        self.m_addRunning.Disable()
        self.m_skip = wx.Button(self.m_panelMain, label=_('Skip (no save)'))
        self.m_saveNext = wx.Button(self.m_panelMain, label=_('Save & Next'))
        for button, save in ((self.m_skip, False), (self.m_saveNext, True)):
            currentActions.Insert(currentActions.GetItemCount() - 1, button, 0, wx.ALL, 5)
            button.Hide()
            button.Disable()
            button.Bind(wx.EVT_BUTTON, lambda event, save=save: self.finishCurrent(save))
        panel.GetSizer().Insert(1, actions, 0, wx.EXPAND)
        mainSizer = self.m_items.GetContainingSizer()
        mainSizer.Detach(self.m_items)
        self.queueSplitter = wx.SplitterWindow(self.m_panelMain, style=wx.SP_LIVE_UPDATE)
        self.queueSplitter.SetMinimumPaneSize(90)
        self.queueSplitter.SetSashGravity(0.6)
        self.m_items.Reparent(self.queueSplitter)
        self.queueSplitter.Initialize(self.m_items)
        mainSizer.Insert(0, self.queueSplitter, 1, wx.EXPAND | wx.ALL, 5)
        self.pendingPanel = wx.Panel(self.queueSplitter)
        pendingSizer = wx.BoxSizer(wx.VERTICAL)
        pendingSizer.Add(wx.StaticText(self.pendingPanel, label=_('New tasks — drop missing files here')), 0, wx.ALL, 4)
        self.pendingItems = BatchList(self.pendingPanel)
        self.m_items.linkedPending = self.pendingItems
        self.m_items.openLinkedPending = self.showPending
        self.pendingItems.SetMinSize((-1, 60))
        pendingSizer.Add(self.pendingItems, 1, wx.EXPAND | wx.ALL, 4)
        queueButton = wx.Button(panel, label=_('Queue prepared tasks'))
        queueButton.Bind(wx.EVT_BUTTON, self.queuePending)
        actions.Add(queueButton, 0, wx.ALL, 4)
        queueButton.Hide()
        languageButton = wx.Button(panel, label=_('Select language…'))
        languageButton.Bind(wx.EVT_BUTTON, self.pendingItems.onMenuLanguageClick)
        actions.Add(languageButton, 0, wx.ALL, 4)
        languageButton.Hide()
        collapseButton = wx.Button(panel, label=_('Collapse preparation area'))
        collapseButton.Bind(wx.EVT_BUTTON, lambda event: self.hidePending())
        actions.Add(collapseButton, 0, wx.ALL, 4)
        collapseButton.Hide()
        self.showPendingButton = wx.Button(panel, label=_('Prepared tasks…'))
        actions.Add(self.showPendingButton, 0, wx.ALL, 4)
        self.showPendingButton.Bind(wx.EVT_BUTTON, lambda event: self.showPending())
        self.pendingControls = (queueButton, languageButton, collapseButton)
        self.pendingPanel.SetSizer(pendingSizer)
        self.pendingPanel.Hide()
        self.pendingBusy = False
        self.nextTasks = []
        self.batchFinished = False
        self.activeTask = None
        self.sync = None
        self.closing = False
        self.startTime = 0.0

        self.m_items.updateEvent.addListener(self.onItemsUpdate)

        self.m_buttonAdd.Bind(wx.EVT_BUTTON, lambda e: self.addFiles())
        self.m_buttonRemove.Bind(wx.EVT_BUTTON, self.m_items.onMenuRemoveClick)
        self.m_buttonStreamSel.Bind(wx.EVT_BUTTON, self.m_items.onMenuStreamSelClick)
        self.m_buttonOutSel.Bind(wx.EVT_BUTTON, self.m_items.onMenuPatternClick)
        self.m_buttonAutoSort.Bind(wx.EVT_BUTTON, self.m_items.onMenuAutoSortClick)
        self.Bind(wx.EVT_MENU, lambda e: self.addFiles(), id=self.m_menuItemAddAuto.GetId())
        self.Bind(wx.EVT_MENU, lambda e: self.addFiles(0), id=self.m_menuItemAddSubs.GetId())
        self.Bind(wx.EVT_MENU, lambda e: self.addFiles(1), id=self.m_menuItemAddRefs.GetId())
        self.Bind(wx.EVT_MENU, lambda e: self.Close(), id=self.m_menuItemClose.GetId())
        self.Bind(wx.EVT_MENU, self.m_items.onMenuAutoSortClick, id=self.m_menuItemAutoSort.GetId())
        self.Bind(wx.EVT_MENU, self.m_items.onMenuRemoveClick, id=self.m_menuItemRemove.GetId())
        self.Bind(wx.EVT_MENU, lambda e: self.m_items.selectColumns([0, 1, 2]), id=self.m_menuItemSelectAll.GetId())
        self.Bind(wx.EVT_MENU, lambda e: self.m_items.selectColumns([0]), id=self.m_menuItemSelectSubs.GetId())
        self.Bind(wx.EVT_MENU, lambda e: self.m_items.selectColumns([1]), id=self.m_menuItemSelectRefs.GetId())
        self.Bind(wx.EVT_MENU, lambda e: self.m_items.selectColumns([2]), id=self.m_menuItemSelectOuts.GetId())
        self.Bind(wx.EVT_MENU, self.m_items.onMenuStreamSelClick, id=self.m_menuItemStreamSel.GetId())
        self.Bind(wx.EVT_MENU, self.m_items.onMenuPatternClick, id=self.m_menuItemOutSel.GetId())
        self.Bind(wx.EVT_MENU, self.m_items.onMenuPropsClick, id=self.m_menuItemProps.GetId())
        self.Bind(wx.EVT_MENU, self.onMenuAboutClick, id=self.m_menuItemAbout.GetId())

        filedrop.setFileDropTarget(self.m_panelAutoDrop, OnDropFiles=self.onPanelAutoDropFiles)

        if tasks:
            self.m_items.addTasks(tasks)

        self.Layout()

    def start(self):
        if self.nextTasks:
            if not self.batchFinished:
                return
            tasks = list(self.nextTasks)
            controller = SyncController(listener=self)
            for task in tasks:
                controller.validateTask(task)
            self.sync.wait()
            self.batchFinished = False
            self.sync = controller
            self.m_panelSyncDone.Hide()
            self.m_bitmapStatus.Hide()
            self.m_buttonStart.Disable()
            self.m_buttonStop.Show()
            self.m_buttonClose.Hide()
            self.m_skip.Show()
            self.m_saveNext.Show()
            self.m_gaugeTotalProgress.SetValue(100 * tasks[0].data['no'])
            self.m_gaugeCurrentProgress.SetValue(0)
            self.startTime = time.monotonic()
            self.suspendBlocker = SuspendBlocker()
            if settings().preventSystemSuspend:
                self.suspendBlocker.lock()
            self.sync.synchronize(tasks, timeout=1.0)
            self.nextTasks.clear()
            self.Layout()
            return
        try:
            tasks = self.m_items.getTasks()
            self.validateLinks(tasks)
            for task in tasks:
                if task.ref and task.ref.type == 'audio' and not task.ref.lang:
                    with LanguagesWin(self) as dlg:
                        dlg.SetTitle(_('Reference language: ') + os.path.basename(task.ref.path))
                        if dlg.ShowModal() != wx.ID_OK:
                            return
                        lang = dlg.GetValue()
                        if not lang or lang == wx.NOT_FOUND:
                            return
                    row = task.data['no']
                    self.m_items.GetItemWindow(row, 1).update(lang=lang)
                    self.m_items.GetItemWindow(row, 2).setState(task.sub, task.ref)
            validator.validateTasks(tasks, outputRequired=True)

            if assetsdlg.validateAssets(self, tasks, askForLang=True):
                self.m_gaugeTotalProgress.SetRange(100 * len(tasks))
                self.goToSyncMode()

                self.sync = SyncController(listener=self)
                self.sync.synchronize(tasks, timeout=1.0)
                self.startTime = time.monotonic()

                self.suspendBlocker = SuspendBlocker()
                if settings().preventSystemSuspend:
                    self.suspendBlocker.lock()
        except:
            self.goToEditMode()
            raise

    @error_dlg
    def addRunningTasks(self, event):
        controller = self.sync
        with wx.Dialog(self, title=_('Add tasks to batch'), size=(900, 500),
                       style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER) as dlg:
            layout = wx.BoxSizer(wx.VERTICAL)
            items = BatchList(dlg)
            layout.Add(wx.StaticText(dlg, label=_('Drop subtitles and references into the appropriate columns.')), 0, wx.ALL, 8)
            layout.Add(items, 1, wx.EXPAND | wx.ALL, 8)
            buttons = wx.BoxSizer(wx.HORIZONTAL)
            for col, label in ((0, _('Add subtitles')), (1, _('Add references'))):
                button = wx.Button(dlg, label=label)
                def choose(evt, col=col):
                    paths = filedlg.showOpenFileDlg(dlg, multiple=True)
                    if paths:
                        items.addFiles(paths, col=col)
                button.Bind(wx.EVT_BUTTON, choose)
                buttons.Add(button, 0, wx.ALL, 4)
            layout.Add(buttons, 0, wx.ALL, 4)
            layout.Add(dlg.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 8)
            dlg.SetSizer(layout)
            if dlg.ShowModal() != wx.ID_OK:
                return
            tasks = items.getTasks()
            if not tasks:
                return
            for task in tasks:
                if task.ref and task.ref.type == 'audio' and not task.ref.lang:
                    with LanguagesWin(self) as langDlg:
                        langDlg.SetTitle(_('Reference language: ') + os.path.basename(task.ref.path))
                        if langDlg.ShowModal() != wx.ID_OK:
                            return
                        lang = langDlg.GetValue()
                        if not lang or lang == wx.NOT_FOUND:
                            return
                        task.ref.lang = lang
            validator.validateTasks(tasks, outputRequired=True)
            if not assetsdlg.validateAssets(self, tasks, updateAssets=False, askForLang=True):
                return
            self.installAdditionalTasks(tasks)

    def validateLinks(self, tasks, previous=()):
        seen = {id(t.out): t.sub for t in previous if t.out}
        for task in tasks:
            if isinstance(task.ref, LinkedRef):
                if seen.get(id(task.ref.sourceOutput)) is not task.ref.sourceSub:
                    raise Error("Linked reference must point to an unchanged earlier task; recreate the link")
                if task.ref.lang != task.ref.sourceSub.lang:
                    raise Error("Source language changed; recreate the linked reference")
            if task.out:
                seen[id(task.out)] = task.sub

    def installAdditionalTasks(self, tasks):
        self.validateLinks(tasks, self.m_items.getTasks())
        start = self.m_items.GetItemCount()
        for i, task in enumerate(tasks):
            task.data['no'] = start + i
        def installRows():
            self.m_items.appendSyncTasks(tasks)
            self.m_gaugeTotalProgress.SetRange(100 * self.m_items.GetItemCount())
        if self.sync is not None and self.sync.appendTasks(tasks, installRows):
            return
        installRows()
        self.nextTasks.extend(tasks)
        if self.batchFinished:
            self.showRestartReady()

    def showRestartReady(self):
        self.m_buttonStart.Enable(bool(self.nextTasks))
        if self.nextTasks:
            self.m_panelSyncDone.Hide()
            self.m_bitmapStatus.Hide()
            self.m_textStatusVal.SetLabel(_('Ready to start {} additional tasks').format(len(self.nextTasks)))
        self.Layout()

    def showPending(self):
        if not self.queueSplitter.IsSplit():
            self.pendingPanel.Show()
            self.queueSplitter.SplitHorizontally(self.m_items, self.pendingPanel,
                max(90, int(self.queueSplitter.GetClientSize().height * 0.55)))
        for button in self.pendingControls:
            button.Show()
        self.m_panelProgress.Layout()
        self.Layout()

    def hidePending(self):
        if self.queueSplitter.IsSplit():
            self.queueSplitter.Unsplit(self.pendingPanel)
        self.pendingPanel.Hide()
        for button in self.pendingControls:
            button.Hide()
        self.m_panelProgress.Layout()
        self.Layout()

    @error_dlg
    def dropRunningFiles(self, paths, col):
        if self.pendingBusy or self.closing:
            return
        self.pendingBusy = True
        try:
            self.showPending()
            self.pendingItems.addFiles(paths, col=col)
        finally:
            self.pendingBusy = False
        self.queuePending(None, automatic=True)

    @error_dlg
    def queuePending(self, event, automatic=False):
        if self.pendingBusy or self.closing:
            return
        tasks = self.pendingItems.getTasks()
        if not tasks:
            return
        self.pendingBusy = True
        try:
            if not automatic:
                for task in tasks:
                    if task.ref and task.ref.type == 'audio' and not task.ref.lang:
                        with LanguagesWin(self) as dlg:
                            dlg.SetTitle(_('Reference language: ') + os.path.basename(task.ref.path))
                            if dlg.ShowModal() != wx.ID_OK:
                                return
                            lang = dlg.GetValue()
                            if not lang or lang == wx.NOT_FOUND:
                                return
                        row = task.data['no']
                        self.pendingItems.GetItemWindow(row, 1).update(lang=lang)
                        self.pendingItems.GetItemWindow(row, 2).setState(task.sub, task.ref)
                tasks = self.pendingItems.getTasks()
            try:
                validator.validateTasks(tasks, outputRequired=True)
            except Error:
                if automatic:
                    return  # keep incomplete rows editable
                raise
            if not assetsdlg.validateAssets(self, tasks, updateAssets=False, askForLang=True):
                return
            self.installAdditionalTasks(tasks)
            self.pendingItems.removeAll()
            self.hidePending()
        finally:
            self.pendingBusy = False

    def stop(self):
        self.m_addRunning.Disable()
        self.m_skip.Disable()
        self.m_saveNext.Disable()
        self.sync and self.sync.terminate()
        self.m_textStatusVal.SetLabel(_('Terminating...'))

    @update_lock
    def goToEditMode(self):
        self.m_skip.Hide()
        self.m_saveNext.Hide()
        self.m_panelProgress.Hide()
        self.m_panelSettings.Show()
        self.m_buttonStop.Show()
        self.m_buttonStop.Hide()
        self.m_buttonClose.Show()
        for no in range(self.m_menubar.GetMenuCount()):
            self.m_menubar.EnableTop(no, True)
        self.nextTasks.clear()
        self.batchFinished = False
        self.m_items.setMode(syncMode=False)
        self.Layout()

    @update_lock
    def goToSyncMode(self):
        self.batchFinished = False
        self.m_items.setMode(syncMode=True)
        self.m_items.SetDropTarget(DropRunning(self.m_items, self.dropRunningFiles))
        self.m_addRunning.Enable()
        self.m_textStatusVal.SetLabel(_('Initializing...'))
        self.m_bitmapStatus.Hide()
        self.m_gaugeCurrentProgress.SetValue(0)
        self.m_gaugeTotalProgress.SetValue(0)
        self.m_panelSettings.Hide()
        self.m_panelSyncDone.Hide()
        self.m_panelProgress.Show()
        self.m_buttonStart.Disable()
        self.m_buttonStop.Show()
        self.m_skip.Show()
        self.m_saveNext.Show()
        self.m_buttonClose.Hide()
        for no in range(self.m_menubar.GetMenuCount()):
            self.m_menubar.EnableTop(no, False)
        self.Layout()

    @update_lock
    def goToDoneMode(self, terminated):
        self.m_items.SetDropTarget(DropRunning(self.m_items, self.dropRunningFiles))
        self.m_addRunning.Enable()
        jobs = list(self.m_items.iterJobs())
        if self.nextTasks:
            jobs = jobs[:-len(self.nextTasks)]
        skipped = sum(getattr(x, "action", None) == "skip" for x in jobs)
        failed = sum(not x.success and getattr(x, "action", None) != "skip" for x in jobs)
        errors = sum(bool(x.errors) for x in jobs if getattr(x, "action", None) != "skip")
        succeeded = not terminated and not failed

        if terminated:
            self.m_textStatusVal.SetLabel(_('Synchronization terminated'))
        elif failed:
            if failed == self.m_items.GetItemCount():
                self.m_textStatusVal.SetLabel(_('Total failure'))
            elif errors:
                self.m_textStatusVal.SetLabel(_('Got errors, synchronization failed'))
            else:
                self.m_textStatusVal.SetLabel(_('Some tasks couldn\'t be synchronized'))
        elif skipped:
            self.m_textStatusVal.SetLabel(_('Batch finished — {} saved, {} skipped').format(sum(bool(x.success) for x in jobs), skipped))
        else:
            if errors:
                self.m_textStatusVal.SetLabel(_('Everything synchronized, but got errors'))
            else:
                self.m_textStatusVal.SetLabel(_('Everything synchronized successfully'))

        icon = None
        if succeeded:
            icon = wx.ArtProvider.GetBitmap(wx.ART_TICK_MARK, wx.ART_BUTTON)
        elif errors:
            icon = wx.ArtProvider.GetBitmap(wx.ART_ERROR, wx.ART_BUTTON)
        else:
            icon = wx.ArtProvider.GetBitmap(wx.ART_CROSS_MARK, wx.ART_BUTTON)

        self.m_bitmapStatus.SetBitmap(icon)
        self.m_bitmapStatus.Show()
        self.m_buttonEditFailed.Enable(failed)
        self.m_panelSyncDone.Show()
        self.m_skip.Hide()
        self.m_saveNext.Hide()
        self.m_buttonStop.Hide()
        self.m_buttonClose.Show()
        self.m_items.clearSelection()
        self.Layout()

    @gui_thread
    @update_lock
    def onJobStart(self, task):
        no = task.data['no']
        self.m_items.clearSelection()
        self.m_items.selectRow(no)
        self.m_items.EnsureVisible(no)
        self.activeTask = task
        self.taskStarted = time.monotonic()
        self.m_skip.Enable()
        self.m_saveNext.Disable()
        self.m_items.getJob(no).jobStart()
        self.onJobUpdate(task)

    @gui_thread
    def onJobEnd(self, task, status, result):
        no = task.data['no']
        job = self.m_items.getJob(no)
        job.jobEnd(status, result)
        job.savedPath = result.path if result.success else None
        status = job.status
        action = getattr(job, 'action', None)
        outcome = (_('Skipped — dependency skipped') if getattr(task, 'dependencySkipped', False) else
                   _('Skipped — not saved') if action == 'skip' else
                   _('Blocked — source output unavailable') if isinstance(task.ref, LinkedRef) and not result.success else
                   _('Saved early') if action == 'save' and result.success else
                   _('Completed') if result.success else
                   _('Stopped') if result.terminated else _('Failed'))
        job.setDescription(outcome, status=status)
        job.setMetrics(status, time.monotonic() - self.taskStarted)
        if action == 'skip':
            job.setStatusIcon(wx.ART_CROSS_MARK)
            job.m_textErrors.Hide()
            job.Layout()
        self.activeTask = None
        self.m_skip.Disable()
        self.m_saveNext.Disable()
        self.m_gaugeCurrentProgress.SetValue(100)

    @gui_thread
    def onJobUpdate(self, task, status=None):
        no = task.data['no']
        if status is not None:
            self.m_items.getJob(no).update(status)
            self.m_items.getJob(no).setMetrics(status, time.monotonic() - self.taskStarted)

        self.m_saveNext.Enable(bool(self.m_skip.IsEnabled() and status and status.correlated))
        progress = 0.0
        if status is not None:
            progress = status.progress
            effort = settings().minEffort
            if effort:
                progress = min(max(progress, status.effort / effort, 0), 1)
        self.m_gaugeCurrentProgress.SetValue(int(100 * progress))
        self.m_gaugeTotalProgress.SetValue(int(100 * (no + progress)))

        if self.sync.isRunning():
            self.updateProgressText(no, progress)

    @gui_thread
    @update_lock
    def onFinish(self, terminated):
        self.m_gaugeTotalProgress.SetValue(self.m_gaugeTotalProgress.GetRange())
        self.batchFinished = True
        self.goToDoneMode(terminated)
        self.suspendBlocker.unlock()

        if terminated:
            result = SyncJobResult(False, True, None)
            for job in list(self.m_items.iterJobs())[:self.m_items.GetItemCount() - len(self.nextTasks)]:
                if not job.ended:
                    job.jobEnd(None, result)
        if self.nextTasks:
            self.m_gaugeTotalProgress.SetValue(100 * (self.m_items.GetItemCount() - len(self.nextTasks)))
        self.showRestartReady()

    @gui_thread
    def onError(self, task, source, error):
        if task:
            no = task.data['no']
            job = self.m_items.getJob(no)
            job.addError(source, error)
            if getattr(job, "action", None) == "skip":
                job.m_textErrors.Hide()
        else:
            showExceptionDlg(self, error)

    def finishCurrent(self, save):
        if self.activeTask is not None and self.sync.finishCurrent(self.activeTask, save):
            self.m_skip.Disable()
            self.m_saveNext.Disable()
            self.m_textStatusVal.SetLabel(_('Finishing current task…'))

    @gui_thread
    def onJobAction(self, task, action):
        self.m_items.getJob(task.data['no']).action = action

    @gui_thread
    def onJobPhase(self, task, phase, elapsed):
        if phase in ('stopping', 'saving', 'cleanup', 'finished'):
            self.m_skip.Disable()
            self.m_saveNext.Disable()
        labels = {'initializing': _('Initializing…'),
                  'synchronizing': _('Synchronizing…'),
                  'stopping': _('Stopping processing…'),
                  'saving': _('Saving subtitles…'),
                  'cleanup': _('Waiting for processing pipelines to finish…'),
                  'finished': _('Cleanup complete')}
        self.m_textStatusVal.SetLabel(_('Task {}: {}').format(task.data['no'] + 1, labels.get(phase, phase)))

    def updateProgressText(self, no, progress):
        total = self.m_items.GetItemCount()
        elapsed = time.monotonic() - self.startTime

        msg = [ _('Task:'), '{} / {}'.format(no+1, total) ]
        if elapsed > 1:
            msg += [ _('Elapsed:'), utils.timeStampFmt(elapsed) ]
        if elapsed > 60 and progress:
            totalProgress = (no + progress) / total
            eta = elapsed / totalProgress - elapsed
            msg += [ _('ETA:'), utils.timeStampApproxFmt(eta) ]

        self.m_textStatusVal.SetLabel(' '.join(msg))

    def onSliderMaxDistScroll(self, event):
        val = self.m_sliderMaxDist.GetValue()
        self.m_textMaxDist.SetLabel(_('{} min').format(val))
        settings().set(windowSize=val * 60)

    def onSliderEffortScroll(self, event):
        val = self.m_sliderEffort.GetValue() / 100
        self.m_textEffort.SetLabel('{:.2f}'.format(val))
        settings().set(minEffort=val)

    @error_dlg
    def onButtonStartClick(self, event):
        settings().save()
        self.start()

    @error_dlg
    def onButtonStopClick(self, event):
        self.stop()
        self.m_buttonStop.Hide()
        self.m_buttonClose.Show()
        self.Layout()

    def onButtonCloseClick(self, event):
        self.Close()

    @error_dlg
    def addFiles(self, col=None):
        wildcard = '|'.join([
                _('All supported files'), subtitleWildcard + ';' + videoWildcard,
                _('Subtitle files'), subtitleWildcard,
                _('Video files'), videoWildcard,
                _('All files'), '*.*' ])

        paths = filedlg.showOpenFileDlg(self, multiple=True, wildcard=wildcard)
        if paths:
            self.m_items.addFiles(paths, col=col)

    @update_lock
    def onButtonEditFailedClick(self, event):
        rows = [ no for no, job in enumerate(self.m_items.iterJobs()) if job.success ]
        for row in reversed(rows):
            self.m_items.removeRow(row)
        self.goToEditMode()

    def onButtonEditAllClick(self, event):
        self.goToEditMode()

    def onButtonEditNewClick(self, event):
        self.m_items.removeAll()
        self.goToEditMode()

    @error_dlg
    def onChoiceLangChoice(self, event):
        lang = self.m_choiceLang.GetValue()
        self.m_items.updateSelectedInputs(lang=lang)

    @update_lock
    def onItemsUpdate(self):
        subLangs = set([ c.item.lang for c in self.m_items.iterSelected(0) if c.isFile() ])
        refLangs = set([ c.item.lang for c in self.m_items.iterSelected(1) if c.isFile() ])
        selLangs = subLangs | refLangs

        isSubSel = bool(subLangs)
        isRefSel = bool(refLangs)
        isOutSel = bool(self.m_items.getFirstSelected(2))

        self.m_buttonRemove.Enable(isSubSel or isRefSel)
        self.m_buttonStreamSel.Enable(isSubSel ^ isRefSel)
        self.m_buttonOutSel.Enable(isOutSel)
        self.m_buttonAutoSort.Enable(isSubSel or isRefSel)

        self.m_menuItemRemove.Enable(isSubSel or isRefSel)
        self.m_menuItemAutoSort.Enable(isSubSel or isRefSel)
        self.m_menuItemStreamSel.Enable(isSubSel ^ isRefSel)
        self.m_menuItemOutSel.Enable(isOutSel)
        self.m_menuItemProps.Enable(isSubSel or isRefSel or isOutSel)

        if len(selLangs) == 1:
            self.m_choiceLang.SetValue(next(iter(selLangs)))
        else:
            self.m_choiceLang.SetValue(wx.NOT_FOUND)

        self.m_buttonLanguage.Enable(isSubSel or isRefSel)
        self.m_buttonStart.Enable(self.m_items.isReadyToSynchronize())

    def onClose(self, event):
        if not self.closing:
            self.closing = True
            self.m_items.updateEvent.removeListener(self.onItemsUpdate)
            self.stop()

            if self.sync and self.sync.isRunning():
                with BusyDlg(self, _('Terminating, please wait...')) as dlg:
                    dlg.ShowModalWhile(self.sync.isRunning)

        parent = self.GetParent()
        if parent:
            parent.Show()

        if event:
            event.Skip()

    @error_dlg
    def onMenuNewClick(self, event):
        if self.m_items.GetItemCount() > 0:
            msg = _('Do you want to clear all items?')
            title = _('Remove items')
            flags = wx.YES_NO | wx.ICON_QUESTION
            with wx.MessageDialog(self, msg, title, flags) as dlg:
                if dlg.ShowModal() == wx.ID_YES:
                    self.m_items.removeAll()

    @error_dlg
    def onMenuAddFolderClick(self, event):
        style = wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST
        with wx.DirDialog(self, _('Select directory'), style=style) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                self.m_items.addFiles([ dlg.GetPath() ], skipMissing=True)

    @error_dlg
    def onMenuImportClick(self, event):
        if self.sync is not None:
            raise Error("Open a new batch window before importing a list")
        wildcard = '*.yaml|*.yaml|{}|*.*'.format(_('All files'))
        path = filedlg.showOpenFileDlg(self, wildcard=wildcard)
        if path:
            tasks = SyncTaskList.load(path)
            self.m_items.removeAll()
            self.m_items.addTasks(tasks)

    @error_dlg
    def onMenuExportClick(self, event):
        if self.sync is not None:
            raise Error("Export the task list before starting synchronization")
        wildcard = '*.yaml|*.yaml|{}|*.*'.format(_('All files'))
        path = filedlg.showSaveFileDlg(self, wildcard=wildcard)
        if path:
            tasks = self.m_items.getTasks()
            SyncTaskList.save(tasks, path)

    @error_dlg
    def onMenuAboutClick(self, event):
        AboutWin(self).ShowModal()

    @error_dlg
    def onPanelAutoDropFiles(self, x, y, filenames):
        self.m_items.addFiles(filenames)
        return True
