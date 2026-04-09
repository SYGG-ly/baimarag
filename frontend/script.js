const { createApp } = Vue;

createApp({
    data() {
        return {
            messages: [],
            userInput: '',
            isLoading: false,
            activeNav: 'newChat',
            API_URL: '/chat',
            abortController: null,
            userId: 'user_' + Math.random().toString(36).substring(2, 11),
            sessionId: 'session_' + Date.now(),
            sessions: [],
            showHistorySidebar: false,
            isComposing: false,
            // 文档管理相关
            documents: [],
            documentsLoading: false,
            selectedFile: null,
            isUploading: false,
            uploadProgress: '',
            // 知识图谱相关
            graphStats: { entities: 0, relations: 0, documents: 0, chunks: 0 },
            graphSearchQuery: '',
            graphSearchResults: [],
            graphData: { nodes: [], edges: [] },
            graphLoading: false,
            hasGraphData: false,
            graphRendered: false,
            selectedEntity: null,
            simulation: null,
            svg: null
        };
    },
    mounted() {
        this.configureMarked();
        // 尝试从 localStorage 恢复用户ID
        const savedUserId = localStorage.getItem('userId');
        if (savedUserId) {
            this.userId = savedUserId;
        } else {
            localStorage.setItem('userId', this.userId);
        }
    },
    methods: {
        configureMarked() {
            marked.setOptions({
                highlight: function(code, lang) {
                    const language = hljs.getLanguage(lang) ? lang : 'plaintext';
                    return hljs.highlight(code, { language }).value;
                },
                langPrefix: 'hljs language-',
                breaks: true,
                gfm: true
            });
        },
        
        parseMarkdown(text) {
            return marked.parse(text);
        },
        
        escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        },
        
        handleCompositionStart() {
            this.isComposing = true;
        },
        
        handleCompositionEnd() {
            this.isComposing = false;
        },
        
        handleKeyDown(event) {
            // 如果是回车键且不是Shift+回车，且不在输入法组合中
            if (event.key === 'Enter' && !event.shiftKey && !this.isComposing) {
                event.preventDefault();
                this.handleSend();
            }
        },
        
        handleStop() {
            if (this.abortController) {
                this.abortController.abort();
            }
        },
        
        async handleSend() {
            const text = this.userInput.trim();
            if (!text || this.isLoading || this.isComposing) return;

            // Add user message
            this.messages.push({
                text: text,
                isUser: true
            });
            
            this.userInput = '';
            this.$nextTick(() => {
                this.resetTextareaHeight();
                this.scrollToBottom();
            });

            // Show loading
            this.isLoading = true;

            // 立刻创建气泡，显示思考动画（二合一：思考 + 流式输出在同一个气泡）
            this.messages.push({ 
                text: '', 
                isUser: false, 
                isThinking: true, 
                ragTrace: null,
                ragSteps: [] 
            });
            const botMsgIdx = this.messages.length - 1;

            // 用于终止请求
            this.abortController = new AbortController();

            try {
                const response = await fetch('/chat/stream', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ 
                        message: text,
                        user_id: this.userId,
                        session_id: this.sessionId
                    }),
                    signal: this.abortController.signal,
                });

                if (!response.ok) throw new Error(`HTTP ${response.status}`);

                const reader = response.body.getReader();
                const decoder = new TextDecoder();
                
                let buffer = '';
                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    
                    buffer += decoder.decode(value, { stream: true });
                    
                    let eventEndIndex;
                    while ((eventEndIndex = buffer.indexOf('\n\n')) !== -1) {
                        const eventStr = buffer.slice(0, eventEndIndex);
                        buffer = buffer.slice(eventEndIndex + 2);
                        
                        if (eventStr.startsWith('data: ')) {
                            const dataStr = eventStr.slice(6);
                            if (dataStr === '[DONE]') continue;
                            try {
                                const data = JSON.parse(dataStr);
                                if (data.type === 'content') {
                                    // 收到第一个 token 时关闭思考动画
                                    if (this.messages[botMsgIdx].isThinking) {
                                        this.messages[botMsgIdx].isThinking = false;
                                    }
                                    this.messages[botMsgIdx].text += data.content;
                                } else if (data.type === 'trace') {
                                    this.messages[botMsgIdx].ragTrace = data.rag_trace;
                                } else if (data.type === 'rag_step') {
                                    // 实时 RAG 检索步骤 — 直接显示在思考气泡内
                                    if (!this.messages[botMsgIdx].ragSteps) {
                                        this.messages[botMsgIdx].ragSteps = [];
                                    }
                                    this.messages[botMsgIdx].ragSteps.push(data.step);
                                } else if (data.type === 'error') {
                                    this.messages[botMsgIdx].isThinking = false;
                                    this.messages[botMsgIdx].text += `\n[Error: ${data.content}]`;
                                }
                            } catch (e) {
                                console.warn('SSE parse error:', e);
                            }
                        }
                    }
                    this.$nextTick(() => this.scrollToBottom());
                }

            } catch (error) {
                if (error.name === 'AbortError') {
                    // 用户主动终止
                    const botMsg = this.messages[botMsgIdx];
                    if (botMsg) {
                        botMsg.isThinking = false;
                        if (!botMsg.text) {
                            botMsg.text = '(已终止回答)';
                        } else {
                            botMsg.text += '\n\n_(回答已被终止)_';
                        }
                    }
                } else {
                    console.error('Error:', error);
                    const botMsg = this.messages[botMsgIdx];
                    if (botMsg) {
                        botMsg.isThinking = false;
                        botMsg.text = `喵呜... 出了点问题：${error.message}`;
                    }
                }
            } finally {
                this.isLoading = false;
                this.abortController = null;
                this.$nextTick(() => this.scrollToBottom());
            }
        },
        
        autoResize(event) {
            const textarea = event.target;
            textarea.style.height = 'auto';
            textarea.style.height = textarea.scrollHeight + 'px';
        },
        
        resetTextareaHeight() {
            if (this.$refs.textarea) {
                this.$refs.textarea.style.height = 'auto';
            }
        },
        
        scrollToBottom() {
            if (this.$refs.chatContainer) {
                this.$refs.chatContainer.scrollTop = this.$refs.chatContainer.scrollHeight;
            }
        },
        
        handleNewChat() {
            this.messages = [];
            this.sessionId = 'session_' + Date.now();
            this.activeNav = 'newChat';
            this.showHistorySidebar = false;
        },
        
        handleClearChat() {
            if (confirm('确定要清空当前对话吗？喵？')) {
                this.messages = [];
            }
        },
        
        async handleHistory() {
            this.activeNav = 'history';
            this.showHistorySidebar = true;
            try {
                const response = await fetch(`/sessions/${this.userId}`);
                if (!response.ok) {
                    throw new Error('Failed to load sessions');
                }
                const data = await response.json();
                this.sessions = data.sessions;
            } catch (error) {
                console.error('Error loading sessions:', error);
                alert('加载历史记录失败：' + error.message);
            }
        },
        
        async loadSession(sessionId) {
            this.sessionId = sessionId;
            this.showHistorySidebar = false;
            this.activeNav = 'newChat';
            
            // 从后端加载历史消息
            try {
                const response = await fetch(`/sessions/${this.userId}/${sessionId}`);
                if (!response.ok) {
                    throw new Error('Failed to load session messages');
                }
                const data = await response.json();
                
                // 转换消息格式并显示
                this.messages = data.messages.map(msg => ({
                    text: msg.content,
                    isUser: msg.type === 'human',
                    ragTrace: msg.rag_trace || null
                }));
                
                this.$nextTick(() => {
                    this.scrollToBottom();
                });
            } catch (error) {
                console.error('Error loading session:', error);
                alert('加载会话失败：' + error.message);
                this.messages = [];
            }
        },

        async deleteSession(sessionId) {
            if (!confirm(`确定要删除会话 "${sessionId}" 吗？`)) {
                return;
            }

            try {
                const response = await fetch(`/sessions/${this.userId}/${sessionId}`, {
                    method: 'DELETE'
                });

                const payload = await response.json().catch(() => ({}));
                if (!response.ok) {
                    throw new Error(payload.detail || 'Delete failed');
                }

                this.sessions = this.sessions.filter(s => s.session_id !== sessionId);

                if (this.sessionId === sessionId) {
                    this.messages = [];
                    this.sessionId = 'session_' + Date.now();
                    this.activeNav = 'newChat';
                }

                if (payload.message) {
                    alert(payload.message);
                }
            } catch (error) {
                console.error('Error deleting session:', error);
                alert('删除会话失败：' + error.message);
            }
        },
        
        handleSettings() {
            this.activeNav = 'settings';
            this.showHistorySidebar = false;
            // 加载文档列表
            this.loadDocuments();
        },
        
        async loadDocuments() {
            this.documentsLoading = true;
            try {
                const response = await fetch('/documents');
                if (!response.ok) {
                    throw new Error('Failed to load documents');
                }
                const data = await response.json();
                this.documents = data.documents;
            } catch (error) {
                console.error('Error loading documents:', error);
                alert('加载文档列表失败：' + error.message);
            } finally {
                this.documentsLoading = false;
            }
        },
        
        handleFileSelect(event) {
            const files = event.target.files;
            if (files && files.length > 0) {
                this.selectedFile = files[0];
                this.uploadProgress = '';
            }
        },
        
        async uploadDocument() {
            if (!this.selectedFile) {
                alert('请先选择文件');
                return;
            }
            
            this.isUploading = true;
            this.uploadProgress = '正在上传...';
            
            try {
                const formData = new FormData();
                formData.append('file', this.selectedFile);
                
                const response = await fetch('/documents/upload', {
                    method: 'POST',
                    body: formData
                });
                
                if (!response.ok) {
                    const error = await response.json();
                    throw new Error(error.detail || 'Upload failed');
                }
                
                const data = await response.json();
                this.uploadProgress = data.message;
                
                // 清空选择
                this.selectedFile = null;
                if (this.$refs.fileInput) {
                    this.$refs.fileInput.value = '';
                }
                
                // 刷新文档列表
                await this.loadDocuments();
                
                // 3秒后清除提示
                setTimeout(() => {
                    this.uploadProgress = '';
                }, 3000);
                
            } catch (error) {
                console.error('Error uploading document:', error);
                this.uploadProgress = '上传失败：' + error.message;
            } finally {
                this.isUploading = false;
            }
        },
        
        async deleteDocument(filename) {
            if (!confirm(`确定要删除文档 "${filename}" 吗？这将同时删除 Milvus 中的所有相关向量。`)) {
                return;
            }
            
            try {
                const response = await fetch(`/documents/${encodeURIComponent(filename)}`, {
                    method: 'DELETE'
                });
                
                if (!response.ok) {
                    const error = await response.json();
                    throw new Error(error.detail || 'Delete failed');
                }
                
                const data = await response.json();
                alert(data.message);
                
                // 刷新文档列表
                await this.loadDocuments();
                
            } catch (error) {
                console.error('Error deleting document:', error);
                alert('删除文档失败：' + error.message);
            }
        },
        
        getFileIcon(fileType) {
            if (fileType === 'PDF') {
                return 'fas fa-file-pdf';
            } else if (fileType === 'Word') {
                return 'fas fa-file-word';
            } else if (fileType === 'Excel') {
                return 'fas fa-file-excel';
            }
            return 'fas fa-file';
        },
        
        getFileIconClass(fileType) {
            if (fileType === 'PDF') {
                return 'pdf';
            } else if (fileType === 'Word') {
                return 'word';
            } else if (fileType === 'Excel') {
                return 'excel';
            }
            return 'default';
        },
        
        setPrompt(text) {
            this.userInput = text;
            this.handleSend();
        },

        // ========== 知识图谱相关方法 ==========

        handleGraphView() {
            this.activeNav = 'graph';
            this.showHistorySidebar = false;
            // 重置图谱数据以确保重新加载
            this.hasGraphData = false;
            this.graphRendered = false;
            this.graphData = { nodes: [], edges: [] };
            this.selectedEntity = null;
            // 加载统计数据
            this.loadGraphStats();
            // 延迟加载图谱，确保 DOM 已准备好
            setTimeout(() => {
                this.loadFullGraph();
            }, 200);
        },

        async loadGraphStats() {
            try {
                const response = await fetch('/graph/stats');
                if (!response.ok) {
                    throw new Error('Failed to load graph stats');
                }
                const data = await response.json();
                this.graphStats = data;
            } catch (error) {
                console.error('Error loading graph stats:', error);
                this.graphStats = { entities: 0, relations: 0, documents: 0, chunks: 0 };
            }
        },

        async searchGraphEntities() {
            if (!this.graphSearchQuery.trim()) {
                this.graphSearchResults = [];
                return;
            }

            try {
                const response = await fetch(`/graph/entities/search?query=${encodeURIComponent(this.graphSearchQuery)}`);
                if (!response.ok) {
                    throw new Error('Failed to search entities');
                }
                const data = await response.json();
                this.graphSearchResults = data.entities;
            } catch (error) {
                console.error('Error searching entities:', error);
                this.graphSearchResults = [];
            }
        },

        async selectGraphEntity(entityName) {
            try {
                const response = await fetch('/graph/query', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ query: entityName, depth: 2 })
                });
                if (!response.ok) {
                    throw new Error('Failed to query entity');
                }
                const data = await response.json();
                this.graphData = {
                    nodes: data.nodes || [],
                    edges: data.edges || []
                };
                this.selectedEntity = data.center;
                this.graphRendered = false;

                // 等待 Vue 完成 DOM 更新后再渲染图谱
                await this.$nextTick();
                await new Promise(resolve => setTimeout(resolve, 100));
                if (this.$refs.graphSvg) {
                    this.renderGraph();
                    this.graphRendered = true;
                }
            } catch (error) {
                console.error('Error selecting entity:', error);
            }
        },

        async loadFullGraph() {
            this.graphLoading = true;
            this.graphRendered = false;
            try {
                const response = await fetch('/graph/visualization?limit=200');
                if (!response.ok) {
                    throw new Error('Failed to load graph');
                }
                const data = await response.json();
                this.graphData = {
                    nodes: data.nodes || [],
                    edges: data.edges || []
                };
                this.hasGraphData = this.graphData.nodes.length > 0;

                // 等待 Vue 完成 DOM 更新后再渲染图谱
                if (this.hasGraphData) {
                    await this.$nextTick();
                    await new Promise(resolve => setTimeout(resolve, 100));
                    console.log('Graph data loaded, attempting render...', this.graphData);
                    if (this.$refs.graphSvg) {
                        this.renderGraph();
                        this.graphRendered = true;
                    } else {
                        console.warn('graphSvg ref not found');
                    }
                }
            } catch (error) {
                console.error('Error loading full graph:', error);
                this.hasGraphData = false;
            } finally {
                this.graphLoading = false;
            }
        },

        renderGraph() {
            const svgElement = this.$refs.graphSvg;
            if (!svgElement) {
                console.warn('SVG element not found');
                return;
            }

            // 清空之前的图
            d3.select(svgElement).selectAll('*').remove();

            const container = this.$refs.graphContainer;
            const width = container ? (container.clientWidth || 800) : 800;
            const height = Math.max(container ? (container.clientHeight || 400) : 400, 350);

            svgElement.setAttribute('width', width);
            svgElement.setAttribute('height', height);

            const svg = d3.select(svgElement);

            // 定义箭头标记
            svg.append('defs').append('marker')
                .attr('id', 'arrowhead')
                .attr('viewBox', '-0 -5 10 10')
                .attr('refX', 25)
                .attr('refY', 0)
                .attr('orient', 'auto')
                .attr('markerWidth', 6)
                .attr('markerHeight', 6)
                .append('svg:path')
                .attr('d', 'M 0,-5 L 10 ,0 L 0,5')
                .attr('fill', '#666');

            // 创建节点颜色映射
            const typeColors = {
                'TECHNOLOGY': '#2D5016',
                'CONCEPT': '#C9A227',
                'PRODUCT': '#8B7355',
                'ORGANIZATION': '#4A90A4',
                'PERSON': '#9B59B6',
                'METHOD': '#E74C3C',
                'DATABASE': '#3498DB',
                'API': '#1ABC9C',
                'LANGUAGE': '#F39C12',
                'OTHER': '#95A5A6',
                'center': '#2D5016'
            };

            const getNodeColor = (type) => typeColors[type] || typeColors['OTHER'];

            // 创建缩放行为
            const zoom = d3.zoom()
                .scaleExtent([0.1, 4])
                .on('zoom', (event) => {
                    g.attr('transform', event.transform);
                });

            svg.call(zoom);

            const g = svg.append('g');

            // 复制数据用于D3
            const nodes = this.graphData.nodes.map(n => ({...n}));
            const edges = this.graphData.edges.map(e => ({...e}));

            if (nodes.length === 0) {
                console.warn('No nodes to render');
                return;
            }

            // 创建力导向图模拟
            const simulation = d3.forceSimulation(nodes)
                .force('link', d3.forceLink(edges).id(d => d.id).distance(120))
                .force('charge', d3.forceManyBody().strength(-400))
                .force('center', d3.forceCenter(width / 2, height / 2))
                .force('collision', d3.forceCollide().radius(40));

            // 绘制边
            const link = g.append('g')
                .attr('class', 'links')
                .selectAll('line')
                .data(edges)
                .enter()
                .append('line')
                .attr('stroke', '#999')
                .attr('stroke-opacity', 0.6)
                .attr('stroke-width', 1.5)
                .attr('marker-end', 'url(#arrowhead)');

            // 绘制边标签
            const linkLabel = g.append('g')
                .attr('class', 'link-labels')
                .selectAll('text')
                .data(edges)
                .enter()
                .append('text')
                .attr('font-size', '10px')
                .attr('fill', '#666')
                .attr('text-anchor', 'middle')
                .text(d => d.label || 'RELATED');

            // 绘制节点组
            const node = g.append('g')
                .attr('class', 'nodes')
                .selectAll('g')
                .data(nodes)
                .enter()
                .append('g')
                .attr('cursor', 'pointer')
                .call(d3.drag()
                    .on('start', dragstarted)
                    .on('drag', dragged)
                    .on('end', dragended))
                .on('click', (event, d) => {
                    event.stopPropagation();
                    this.selectedEntity = d;
                });

            // 绘制节点圆圈
            node.append('circle')
                .attr('r', d => d.nodeType === 'center' ? 22 : 16)
                .attr('fill', d => getNodeColor(d.type))
                .attr('stroke', '#fff')
                .attr('stroke-width', 2)
                .style('filter', d => d.nodeType === 'center' ? 'drop-shadow(0 2px 4px rgba(0,0,0,0.3))' : 'none');

            // 绘制节点标签
            node.append('text')
                .attr('dx', 22)
                .attr('dy', 4)
                .attr('font-size', '12px')
                .attr('fill', '#333')
                .attr('font-weight', d => d.nodeType === 'center' ? 'bold' : 'normal')
                .text(d => d.label);

            // 更新位置
            simulation.on('tick', () => {
                link
                    .attr('x1', d => d.source.x)
                    .attr('y1', d => d.source.y)
                    .attr('x2', d => d.target.x)
                    .attr('y2', d => d.target.y);

                linkLabel
                    .attr('x', d => (d.source.x + d.target.x) / 2)
                    .attr('y', d => (d.source.y + d.target.y) / 2);

                node.attr('transform', d => `translate(${d.x},${d.y})`);
            });

            // 拖拽函数
            const self = this;
            function dragstarted(event, d) {
                if (!event.active) simulation.alphaTarget(0.3).restart();
                d.fx = d.x;
                d.fy = d.y;
            }

            function dragged(event, d) {
                d.fx = event.x;
                d.fy = event.y;
            }

            function dragended(event, d) {
                if (!event.active) simulation.alphaTarget(0);
                d.fx = null;
                d.fy = null;
            }
        },

        getNodeLabel(nodeId) {
            const node = this.graphData.nodes.find(n => n.id === nodeId);
            return node ? node.label : nodeId;
        },

        getRelatedEdges(nodeId) {
            return this.graphData.edges.filter(e => e.source === nodeId || e.target === nodeId);
        },

        getEntityTypeClass(type) {
            const classMap = {
                'TECHNOLOGY': 'tech',
                'CONCEPT': 'concept',
                'PRODUCT': 'product',
                'ORGANIZATION': 'org',
                'PERSON': 'person',
                'METHOD': 'method',
                'DATABASE': 'db',
                'API': 'api',
                'LANGUAGE': 'lang',
                'OTHER': 'other'
            };
            return classMap[type] || 'other';
        }
    },
    watch: {
        messages: {
            handler() {
                this.$nextTick(() => {
                    this.scrollToBottom();
                });
            },
            deep: true
        }
    }
}).mount('#app');
