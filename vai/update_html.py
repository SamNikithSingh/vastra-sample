import re
import sys

def main():
    filepath = r'C:\vai\index.html'
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Update PromptBuilder.getDetailParts
    content = re.sub(
        r"static getDetailParts\(\) \{\s+return \[\s+'bodice front',\s+'bodice back',\s+'sleeve detail',\s+'skirt hem',\s+'dupatta',\s+'embroidery detail'\s+\];\s+\}",
        """static getDetailParts() {
        return [
          'Embroidery Detail',
          'Fabric Texture',
          'Back Design'
        ];
      }""",
        content
    )

    # 2. Remove HuggingFaceClient
    hf_start = content.find('class HuggingFaceClient {')
    hf_end = content.find('// ============================================================================', hf_start)
    if hf_start != -1 and hf_end != -1:
        # also include the header comment
        hf_header_start = content.rfind('// HUGGING FACE API CLIENT', 0, hf_start)
        if hf_header_start != -1:
            hf_header_start = content.rfind('// ===', 0, hf_header_start)
            content = content[:hf_header_start] + content[hf_end:]
            
    # 3. Rewrite GenerationOrchestrator class entirely
    go_start = content.find('class GenerationOrchestrator {')
    go_end = content.find('// ============================================================================', go_start)
    
    new_go_code = """class GenerationOrchestrator {
      constructor(stateManager) {
        this.stateManager = stateManager;
      }

      async generateDesign(userPrompt) {
        if (!userPrompt || typeof userPrompt !== 'string') {
          throw new Error('Invalid userPrompt: must be a non-empty string');
        }

        try {
          const metadata = this.extractOutfitMetadata(userPrompt);
          const generationId = `gen_${Date.now()}`;
          this.stateManager.updateGeneration({
            id: generationId,
            userPrompt: userPrompt,
            outfitTitle: metadata.title,
            progress: 0,
            currentStep: 'Starting generation...',
            mannequinImage: null,
            detailImages: PromptBuilder.getDetailParts().map(part => ({ part: part, imageUrl: null, status: 'pending' }))
          });

          // Typing indicator
          const typingMessageId = `msg_${Date.now()}_typing`;
          this.stateManager.addMessage({ id: typingMessageId, type: 'ai', content: '<div class="typing-indicator"><span></span><span></span><span></span></div>', timestamp: Date.now() });
          
          await new Promise(resolve => setTimeout(resolve, 1500));
          
          const state = this.stateManager.getState();
          this.stateManager.setState({ messages: state.messages.filter(msg => msg.id !== typingMessageId) });

          // Confirm message
          this.stateManager.addMessage({ id: `msg_${Date.now()}_confirm`, type: 'ai', content: `Got it! Generating your ${metadata.title.toLowerCase()}...`, timestamp: Date.now() });

          // Design card
          const designCardMessage = {
            id: `msg_${Date.now()}_card`,
            type: 'ai',
            content: '',
            timestamp: Date.now(),
            designCard: {
              outfitTitle: metadata.title,
              occasion: metadata.occasion,
              fabric: metadata.fabric,
              progress: 0,
              progressLabel: 'Generating layout from Vastra AI Backend...',
              mannequinUrl: null,
              detailImages: PromptBuilder.getDetailParts().map(part => ({ part: part, imageUrl: null, status: 'pending' }))
            }
          };
          this.stateManager.addMessage(designCardMessage);

          // API call
          const response = await fetch('http://127.0.0.1:5000/generate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt: userPrompt })
          });

          if (!response.ok) {
            throw new Error(`API error: ${response.status}`);
          }

          const data = await response.json();
          if (data.status !== 'success' || !data.images || data.images.length < 4) {
             throw new Error(data.message || 'Failed to generate 4 images from backend');
          }

          // Images: [mannequin, embroidery, fabric, back_design]
          const mannequinUrl = data.images[0];
          const detailUrls = data.images.slice(1, 4);

          const detailImages = PromptBuilder.getDetailParts().map((part, index) => ({
             part: part,
             imageUrl: detailUrls[index],
             status: 'complete'
          }));

          // Complete
          this.updateDesignCardInMessage(designCardMessage.id, {
            mannequinUrl: mannequinUrl,
            detailImages: detailImages,
            progress: 7,
            progressLabel: 'Complete!'
          });

          this.stateManager.clearGeneration();
          this.stateManager.addMessage({ id: `msg_${Date.now()}_complete`, type: 'ai', content: 'Your design is ready! Want to try a variation?', timestamp: Date.now() });

        } catch (error) {
          this.stateManager.clearGeneration();
          this.stateManager.addMessage({ id: `msg_${Date.now()}_error`, type: 'system', content: this.getErrorMessage(error), timestamp: Date.now() });
        }
      }

      extractOutfitMetadata(userPrompt) {
        let title = 'Custom Design'; let occasion = 'Casual'; let fabric = 'Mixed';
        const garmentTypes = ['lehenga', 'saree', 'anarkali', 'sharara', 'kurta', 'salwar', 'dupatta', 'gown'];
        const lowerPrompt = userPrompt.toLowerCase();
        for (const garment of garmentTypes) { if (lowerPrompt.includes(garment)) { title = garment.charAt(0).toUpperCase() + garment.slice(1); break; } }
        const occasions = { 'bridal': 'Bridal', 'wedding': 'Wedding', 'party': 'Party', 'festive': 'Festive', 'casual': 'Casual', 'formal': 'Formal', 'traditional': 'Traditional' };
        for (const [keyword, occasionName] of Object.entries(occasions)) { if (lowerPrompt.includes(keyword)) { occasion = occasionName; break; } }
        const fabrics = { 'silk': 'Silk', 'cotton': 'Cotton', 'chiffon': 'Chiffon', 'georgette': 'Georgette', 'velvet': 'Velvet', 'satin': 'Satin', 'brocade': 'Brocade', 'net': 'Net' };
        for (const [keyword, fabricName] of Object.entries(fabrics)) { if (lowerPrompt.includes(keyword)) { fabric = fabricName; break; } }
        return { title, occasion, fabric };
      }

      updateDesignCardInMessage(messageId, updates) {
        const state = this.stateManager.getState();
        const messages = [...state.messages];
        const messageIndex = messages.findIndex(msg => msg.id === messageId);
        if (messageIndex !== -1 && messages[messageIndex].designCard) {
          messages[messageIndex] = { ...messages[messageIndex], designCard: { ...messages[messageIndex].designCard, ...updates } };
          this.stateManager.setState({ messages });
        }
      }

      getErrorMessage(error) {
        return `Connection failed or backend error: ${error.message}. Please make sure local Flask server is running.`;
      }
    }
"""
    if go_start != -1 and go_end != -1:
        content = content[:go_start] + new_go_code + content[go_end:]
        
    # 4. Remove handleSendMessage API Key logic
    handle_sm = """async function handleSendMessage() {
      const messageInput = document.getElementById('messageInput');
      const message = messageInput.value.trim();

      if (!message) {
        return;
      }

      // Create message object
      const messageObj = {
        id: `msg_${Date.now()}`,
        type: 'user',
        content: message,
        timestamp: Date.now()
      };

      // Add message to state
      stateManager.addMessage(messageObj);

      // Clear input
      messageInput.value = '';

      // Reset textarea height to minimum (48px)
      messageInput.style.height = '48px';

      // Trigger image generation
      try {
        const orchestrator = new GenerationOrchestrator(stateManager);
        await orchestrator.generateDesign(message);
      } catch (error) {
        console.error('Generation error:', error);
      }
    }"""
    
    # replace handleSendMessage async function exactly
    hsm_start = content.find('async function handleSendMessage() {')
    hsm_end = content.find('function setupInputBar()', hsm_start)
    if hsm_start != -1 and hsm_end != -1:
        # find the exact end of handleSendMessage, maybe some whitespace before function setupInputBar
        real_end = content.rfind('}', hsm_start, hsm_end) + 1
        content = content[:hsm_start] + handle_sm + '\n\n    /**\n     * Setup input bar event listeners' + content[content.find('function setupInputBar()'):]

    # 5. Remove Settings UI header modifications
    # Remove the settings button logic and status checking in header
    render_header_new = """function renderHeader() {
      return `
        <div class="header-left">
          <h1 class="brand-name">Vastra AI</h1>
        </div>
        <div class="header-right">
          <div class="status-indicator">
            <div class="status-dot green"></div>
            <span class="status-text">Backend Ready</span>
          </div>
        </div>
      `;
    }"""
    
    header_start = content.find('function renderHeader(apiKeyExists)')
    header_end = content.find('function updateHeader()', header_start)
    if header_start != -1 and header_end != -1:
        real_end = content.rfind('}', header_start, header_end) + 1
        content = content[:header_start] + render_header_new + '\n\n    /**\n     * Update the header in the DOM' + content[content.find('function updateHeader()'):]

    update_header_new = """function updateHeader() {
      const headerElement = document.querySelector('.header');
      if (headerElement) {
        headerElement.innerHTML = renderHeader();
      }
    }"""
    uh_start = content.find('function updateHeader() {')
    uh_end = content.find('function maskAPIKey(key)', uh_start)
    if uh_start != -1 and uh_end != -1:
        # Actually replace from uh_start to the end of renderSettingsDrawer stuff
        pass 
        
    # Let's just remove the settings drawer entirely from DOM rendering.
    # Replace renderSettingsDrawer, updateSettingsDrawer, maskAPIKey, attachSettingsEventListeners with nothing
    rem_start = content.find('    /**\n     * Mask API key to show only last 6 characters')
    rem_end = content.find('    // ============================================================================\n    // CHAT INTERFACE COMPONENTS')
    if rem_start != -1 and rem_end != -1:
        content = content[:rem_start] + content[rem_end:]
        
    # Also fix stateManager subscribe in updateHeader
    uh_start = content.find('function updateHeader() {')
    uh_end = content.find('// ============================================================================\n    // CHAT INTERFACE COMPONENTS', uh_start)
    if uh_start != -1 and uh_end != -1:
        pass # we handled rem_start already, let's fix uh_start to rem_start
        content = content[:uh_start] + update_header_new + '\n\n' + content[rem_start:]

    # Remove settings drawer update in stateManager.subscribe
    sub_start = content.find('stateManager.subscribe((state) => {')
    sub_end = content.find('});', sub_start)
    if sub_start != -1 and sub_end != -1:
        sub_code = """stateManager.subscribe((state) => {
      updateHeader();
      updateChatInterface();
      updateLightbox();
    });"""
        content = content[:sub_start] + sub_code + content[sub_end+3:]

    # Remove updateSettingsDrawer from initial render
    init_start = content.find('updateHeader();\n    updateSettingsDrawer();')
    init_end = content.find('updateChatInterface();', init_start)
    if init_start != -1 and init_end != -1:
        content = content.replace('updateHeader();\n    updateSettingsDrawer();', 'updateHeader();')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
        
    print("Modifications complete.")

if __name__ == '__main__':
    main()
