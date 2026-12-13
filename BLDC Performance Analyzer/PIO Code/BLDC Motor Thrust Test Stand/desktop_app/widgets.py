import pyqtgraph as pg

class LivePlotViewBox(pg.ViewBox):
    """
    Custom PyQtGraph ViewBox that ensures user double-clicks inside the graph area
    immediately re-enable auto-ranging on both axes and re-focus the data.
    """
    def mouseDoubleClickEvent(self, ev):
        self.enableAutoRange(axis=pg.ViewBox.XYAxes, enable=True)
        self.autoRange()
        ev.accept()

class ClickablePlotWidget(pg.PlotWidget):
    """
    PlotWidget utilizing LivePlotViewBox to prevent graphs from becoming permanently
    static/unfocused after mouse interactions.
    """
    def __init__(self, *args, **kwargs):
        custom_vb = LivePlotViewBox()
        super().__init__(*args, viewBox=custom_vb, **kwargs)
        
    def mouseDoubleClickEvent(self, event):
        self.getPlotItem().enableAutoRange(axis='x', enable=True)
        self.getPlotItem().enableAutoRange(axis='y', enable=True)
        self.getPlotItem().autoRange()
        super().mouseDoubleClickEvent(event)
