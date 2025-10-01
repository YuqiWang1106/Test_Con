import React, { useState, useRef } from 'react';

const DraggableLayout = () => {
  const [positions, setPositions] = useState(['code', 'chat', 'preview']);
  const [dragging, setDragging] = useState(null);
  const dragOverRef = useRef(null);

  const handleDragStart = (e, panel) => {
    setDragging(panel);
    e.dataTransfer.effectAllowed = 'move';
  };

  const handleDragOver = (e, panel) => {
    e.preventDefault();
    dragOverRef.current = panel;
  };

  const handleDrop = (e, targetPanel) => {
    e.preventDefault();
    if (dragging === targetPanel) return;

    const newPositions = [...positions];
    const dragIndex = newPositions.indexOf(dragging);
    const dropIndex = newPositions.indexOf(targetPanel);
    
    newPositions.splice(dragIndex, 1);
    newPositions.splice(dropIndex, 0, dragging);
    
    setPositions(newPositions);
    setDragging(null);
  };

  const getPanelContent = (panel) => {
    switch (panel) {
      case 'code':
        return (
          <div className="flex flex-col h-full">
            <h2 className="text-lg font-semibold mb-4">Python Code Input</h2>
            <div id="pythonCodeEditor" className="flex-grow mb-4"></div>
            <div className="flex gap-2">
              <button onClick={() => window.runPythonCode()} className="px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600">
                Run Code
              </button>
              <button onClick={() => window.executeCode()} className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700">
                Execute Code
              </button>
            </div>
            <div id="codeOutput" className="hidden mt-4 bg-gray-800 text-white p-4 rounded"></div>
          </div>
        );
      case 'chat':
        return (
          <div className="flex flex-col h-full">
            <div id="chatMessages" className="flex-grow overflow-y-auto mb-4"></div>
            <div className="flex flex-col">
              <textarea 
                id="messageInput"
                className="w-full p-2 border rounded mb-2"
                placeholder="Type your message here..."
                rows="3"
              ></textarea>
              <div className="flex justify-end gap-2">
                <button onClick={() => window.clearChat()} className="px-4 py-2 bg-gray-500 text-white rounded hover:bg-gray-600">
                  Clear Chat
                </button>
                <button onClick={() => window.sendMessage()} className="px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600">
                  Send
                </button>
              </div>
            </div>
          </div>
        );
      case 'preview':
        return (
          <div className="h-full">
            <h2 className="text-lg font-semibold mb-4">Document Preview</h2>
            <iframe 
              id="assignmentIframe"
              className="w-full h-[calc(100%-2rem)] border-0 rounded"
              src=""
            ></iframe>
          </div>
        );
      default:
        return null;
    }
  };

  return (
    <div className="flex gap-4 p-4 h-[calc(100vh-4rem)]">
      {positions.map((panel) => (
        <div
          key={panel}
          draggable
          onDragStart={(e) => handleDragStart(e, panel)}
          onDragOver={(e) => handleDragOver(e, panel)}
          onDrop={(e) => handleDrop(e, panel)}
          className={`flex-1 min-w-[300px] p-4 bg-white rounded-lg shadow-md overflow-hidden
            ${dragging === panel ? 'opacity-50' : 'opacity-100'}
            ${dragOverRef.current === panel ? 'border-2 border-blue-500' : 'border border-gray-200'}`}
        >
          {getPanelContent(panel)}
        </div>
      ))}
    </div>
  );
};

export default DraggableLayout;