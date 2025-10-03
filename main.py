from typing import Type, Optional

import svgwrite
from svgwrite.container import Group, Marker, BaseElement
from svgwrite.path import Path
from svgwrite.shapes import Line, Rect
from svgwrite.text import Text


class Point:
	def __init__(self, x: float, y: float):
		self.x: float = x
		self.y: float = y

	def __str__(self):
		return f"Point({self.x}, {self.y})"

	def __repr__(self):
		return f"({self.x}, {self.y})"

	@property
	def as_tuple(self) -> tuple:
		return self.x, self.y


class SvgElement:
	def __init__(self, chart: 'Chart'):
		self.chart: Chart = chart
		self.stroke: str = self.chart.parameters.stroke

	@property
	def svg(self) -> BaseElement:
		"""Parses parameters into SVG. Should only happen on export."""
		raise NotImplementedError


class LineElement(SvgElement):
	def __init__(self, chart: 'Chart', x1: float, y1: float, x2: float, y2: float, arrow: bool = False):
		super().__init__(chart)
		self.start: Point = Point(x1, y1)
		self.end: Point = Point(x2, y2)
		self.arrow: bool = arrow

	def __str__(self):
		return f"Line({self.start}, {self.end})"

	@property
	def svg(self):
		element: Line = self.chart.dwg.line(
			self.start.as_tuple,
			self.end.as_tuple,
			stroke=self.stroke
		)
		if self.arrow:
			print("SVG arrow", self.start, self)
			element.update({"class": "arrow"})
			element['marker-end'] = self.chart.marker.get_funciri()
		return element


class LinePathElement(SvgElement):
	def __init__(self, chart: 'Chart', lines: list[LineElement] = None):
		super().__init__(chart)
		self.lines: list[LineElement] = []
		if lines:
			self.lines += lines

	@property
	def svg(self):
		element: Group = self.chart.dwg.g()
		element.update({"class": "linepath"})
		for block in self.lines:
			element.add(block.svg)
		return element

	def generate_path(self, points: list[Point]):
		if len(points) < 2:
			raise Exception
		for i in range(1, len(points)):
			line: LineElement = self.chart.create_line(
				points[i-1].x,
				points[i-1].y,
				points[i].x,
				points[i].y
			)
			if i+1 == len(points):
				line.arrow = True
			self.lines.append(line)


class TextElement(SvgElement):
	def __init__(self, chart: 'Chart', x: float, y: float, text: str, v_centered: bool = True, h_centered: bool = True):
		super().__init__(chart)
		self.position: Point = Point(x, y)
		self.text: str = text
		self.v_centered: bool = v_centered
		self.h_centered: bool = h_centered

	def __str__(self):
		return f"Text({self.position.as_tuple}, {self.text})"

	def __repr__(self):
		return str(self)

	@property
	def svg(self):
		extra_params: dict = {}
		# The default anchor is the bottom left corner
		if self.v_centered:
			extra_params["alignment-baseline"] = "central"
		if self.h_centered:
			extra_params["text-anchor"] = "middle"

		element: Text = self.chart.dwg.text(
			self.text,
			insert=self.position.as_tuple,
			fill=self.stroke,
			**extra_params
		)
		return element


class BlockTextElement(SvgElement):
	def __init__(self, chart: 'Chart', block: 'BlockElement', text: str):
		super().__init__(chart)
		self.block: BlockElement = block
		self.text: str = text

	@property
	def svg(self):
		element: Text = self.chart.dwg.text(
			self.text,
			insert=(self.block.x + self.block.width / 2, self.block.y + self.block.height / 2),
			fill=self.stroke,
			**{"text-anchor": "middle", "alignment-baseline": "central"}
		)
		return element


class Connectors:
	def __init__(self, block: 'BlockElement'):
		self.block: BlockElement = block

	@property
	def top(self) -> Point:
		point: Point = Point(self.block.x + self.block.width / 2, self.block.y)
		return point

	@property
	def bottom(self) -> Point:
		point: Point = Point(self.block.x + self.block.width / 2, self.block.y + self.block.height)
		return point

	@property
	def left(self) -> Point:
		point: Point = Point(self.block.x, self.block.y + self.block.height / 2)
		return point

	@property
	def right(self) -> Point:
		point: Point = Point(self.block.x + self.block.width, self.block.y + self.block.height / 2)
		return point


class BlockElement(SvgElement):
	def __init__(self, chart: 'Chart', x: float, y: float, width: float, height: float, filled: bool):
		super().__init__(chart)
		self.x: float = x
		self.y: float = y
		self.width: float = width
		self.height: float = height
		self.position: Point = Point(self.x, self.y)
		self.size: Point = Point(self.width, self.height)
		self.connectors: Connectors = Connectors(self)
		self.filled: bool = filled
		self.text_element: Optional[BlockTextElement] = None
		self.connections: list[BlockElement] = []

	def __str__(self):
		return f"Block({self.position.as_tuple}, {self.size.as_tuple})"

	def __repr__(self):
		return str(self)

	@property
	def center(self):
		return Point(self.x + self.width / 2, self.y + self.height / 2)

	@property
	def svg(self):
		raise NotImplementedError

	def insert_textblock(self, text: str) -> BlockTextElement:
		text_element: BlockTextElement = BlockTextElement(self.chart, self, text)
		self.text_element = text_element
		return text_element

	def connect(self, other: 'BlockElement') -> None:
		self.connections.append(other)

	def render_connection(self, other: 'BlockElement'):
		if self.connectors.bottom.y < other.connectors.bottom.y:
			line: LineElement = self.chart.create_line(
				self.connectors.bottom.x,
				self.connectors.bottom.y,
				other.connectors.top.x,
				other.connectors.top.y,
				True
			)
			self.chart.queue_add(line)
		elif other.connectors.bottom.y < self.connectors.bottom.y:
			line = self.chart.create_line(
				other.connectors.bottom.x,
				other.connectors.bottom.y,
				self.connectors.top.x,
				self.connectors.top.y,
				True
			)
			self.chart.queue_add(line)


class Box(BlockElement):
	@property
	def svg(self):
		if self.filled:
			element: Rect = self.chart.dwg.rect(
				self.position.as_tuple,
				self.size.as_tuple,
				stroke=self.stroke
			)
			element.update({"class": "rect"})
		else:
			element: Group = self.chart.dwg.g()
			line: LineElement = self.chart.create_line(self.x, self.y, self.x + self.width, self.y)
			element.add(line.svg)
			line: LineElement = self.chart.create_line(self.x, self.y, self.x, self.y + self.height)
			element.add(line.svg)
			line: LineElement = self.chart.create_line(self.x + self.width, self.y, self.x + self.width, self.y + self.height)
			element.add(line.svg)
			line: LineElement = self.chart.create_line(self.x, self.y + self.height, self.x + self.width, self.y + self.height)
			element.add(line.svg)
		if self.text_element:
			element.update({"class": "textbox"})
			element.add(self.text_element.svg)
		else:
			element.update({"class": "box"})
		for connection in self.connections:
			print("Connections", self.connections)
			self.render_connection(connection)
		return element


class Rombus(BlockElement):
	@property
	def svg(self):
		element: Group = self.chart.dwg.g()
		element.update({"class": "rombus"})
		line: LineElement = self.chart.create_line(self.connectors.top.x, self.connectors.top.y, self.connectors.right.x, self.connectors.right.y)
		element.add(line.svg)
		line: LineElement = self.chart.create_line(self.connectors.right.x, self.connectors.right.y, self.connectors.bottom.x, self.connectors.bottom.y)
		element.add(line.svg)
		line: LineElement = self.chart.create_line(self.connectors.bottom.x, self.connectors.bottom.y, self.connectors.left.x, self.connectors.left.y)
		element.add(line.svg)
		line: LineElement = self.chart.create_line(self.connectors.left.x, self.connectors.left.y, self.connectors.top.x, self.connectors.top.y)
		element.add(line.svg)
		if self.text_element:
			element.add(self.text_element.svg)
		for connection in self.connections:
			print("Connections", self.connections)
			self.render_connection(connection)
		return element


class Lane(SvgElement):
	def __init__(self, chart: 'Chart', x: float, y: float):
		super().__init__(chart)
		self.position: Point = Point(x, y)
		self.column: list[BlockElement] = []

	def __str__(self):
		return f"Lane({self.position.as_tuple}, {self.column})"

	def __repr__(self):
		return str(self)

	@property
	def svg(self):
		self.center_blocks()
		element: Group = self.chart.dwg.g()
		element.update({"class": "lane"})
		for block in self.column:
			element.add(block.svg)
		return element

	@property
	def width(self) -> float:
		max_width: float = 0
		for block in self.column:
			if block.width > max_width:
				max_width = block.width
		return max_width

	def add(self, block: BlockElement):
		self.column.append(block)
		if len(self.column) > 1:
			self.column[-2].connect(self.column[-1])

	def center_blocks(self):
		current_height: float = self.chart.parameters.block_margin
		max_width: float = self.width
		for block in self.column:
			block.x = self.chart.parameters.left_margin + (max_width - block.width) / 2
			block.y = current_height
			current_height += block.height + self.chart.parameters.block_margin


class Parameters:
	def __init__(self):
		self.file_name: str = "test.svg"
		self.stroke: str = svgwrite.rgb(0, 0, 0, '%')  # Black
		self.left_margin: float = 10
		self.block_margin: float = 15
		self.block_height: float = 20
		self.marker_size: float = 6


class Chart:
	def __init__(self):
		self.parameters: Parameters = Parameters()
		self.dwg: svgwrite.Drawing = svgwrite.Drawing(self.parameters.file_name)
		self.marker: Marker = self.setup_marker()

		self.lane: Lane = Lane(self, self.parameters.left_margin, self.parameters.block_margin)
		self.render_queue: list[SvgElement] = []

	def setup_marker(self) -> Marker:
		size: float = self.parameters.marker_size
		marker: Marker = self.dwg.marker(
			id="arrow",
			insert=(size, size / 2),
			size=(size, size),
			orient="auto"
		)
		path: Path = self.dwg.path(d=f"M 0 0 L {size} {size / 2} L 0 {size} z")
		marker.add(path)
		self.dwg.defs.add(marker)
		return marker

	def queue_add(self, element: SvgElement):
		self.render_queue.append(element)

	def save(self):
		print("Final render")
		self.render_queue.append(self.lane)
		print("Queue:", self.render_queue)
		for element in self.render_queue:
			print("Rendering:", element)
			self.dwg.add(element.svg)
		self.dwg.save()

	def change_color(self, r: int, g: int, b: int) -> None:
		self.parameters.stroke = svgwrite.rgb(r, g, b, '%')

	def create_line(self, x1: float, y1: float, x2: float, y2: float, arrow: bool = False) -> LineElement:
		line: LineElement = LineElement(self, x1, y1, x2, y2, arrow)
		return line

	def create_linepath(self, lines: list[LineElement] = None) -> LinePathElement:
		linepath: LinePathElement = LinePathElement(self, lines)
		return linepath

	def create_text(self, x: float, y: float, text: str, v_centered: bool = True, h_centered: bool = True) -> TextElement:
		text_element: TextElement = TextElement(self, x, y, text, v_centered, h_centered)
		return text_element

	def create_rect(self, x: float, y: float, width: float, height: float, filled: bool = False) -> Box:
		block: Box = Box(self, x, y, width, height, filled)
		return block

	def create_rombus(self, x: float, y: float, width: float, height: float, filled: bool = False) -> Rombus:
		block: Rombus = Rombus(self, x, y, width, height, filled)
		return block

	def get_test_size(self, text: str) -> float:
		return len(text) * 10

	def create_textbox(self, block_type, x: float, y: float, text: str) -> BlockElement:
		if block_type is Box:
			x_width: float = self.get_test_size(text)
			block: Box = self.create_rect(x, y, x_width, self.parameters.block_height, False)
		elif block_type is Rombus:
			x_width: float = self.get_test_size(text)
			block: Rombus = self.create_rombus(x, y, x_width, self.parameters.block_height * 2, False)
		else:
			raise Exception
		block.insert_textblock(text)
		return block

	def add_lane_block(self, block_type: Type[BlockElement], text: str) -> BlockElement:
		block: BlockElement = self.create_textbox(
			block_type,
			self.parameters.left_margin,
			self.parameters.block_margin + ((self.parameters.block_margin + self.parameters.block_height) * len(self.lane.column)),
			text
		)
		self.lane.add(block)
		return block


def main():
	chart: Chart = Chart()
	chart.add_lane_block(Box, "Test1")
	block_a = chart.add_lane_block(Rombus, "Text box # 2")
	chart.add_lane_block(Box, "A rect that says 3")
	chart.add_lane_block(Box, "four")
	block_b = chart.add_lane_block(Rombus, "Split up")
	chart.add_lane_block(Box, "s")
	text: TextElement = chart.create_text(16, 16, "Hello World", True, False)
	chart.queue_add(text)
	text.stroke = "red"
	linepath: LinePathElement = chart.create_linepath()
	chart.lane.center_blocks()
	linepath.generate_path([
		block_a.connectors.right,
		Point(block_a.connectors.right.x + 16, block_a.connectors.right.y),
		Point(block_b.connectors.right.x + 32, block_b.connectors.right.y),
		block_b.connectors.right
	])
	chart.queue_add(linepath)
	chart.save()


if __name__ == '__main__':
	main()
