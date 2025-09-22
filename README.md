# Somfy Huna Home Assistant Integration

Somfy sold the Huna range of blinds for a short while from 2018 to late 2019. These blinds use Bluetooth rather than the Somfy RTS protocol.  

After owning one of these blinds for six years I finally got around to figuring out the protocol and writing a Home Assistant integration - with the help of some AI and the decompiled Android APK. 

## Features

- **Position control**: Set blind position from 0% (open) to 100% (closed)
- **Movement commands**: Open, close, and stop blind movement
- **Real-time status**: Monitor blind position and movement status
- **Battery efficient**: Maintains connections only when necessary
- **Automatic discovery**: Finds Somfy Huna blinds via Bluetooth
- **Manual configuration**: Support for manual MAC address entry

## Installation

### HACS (Recommended)

1. Add this repository to HACS as a custom repository
2. Install the "Somfy Huna" integration
3. Restart Home Assistant

### Manual Installation

1. Copy the `custom_components/somfy_huna` folder to your Home Assistant `custom_components` directory
2. Restart Home Assistant

## Setup

### Automatic Discovery

1. Go to Settings → Devices & Services
2. Click "Add Integration"
3. Search for "Somfy Huna" 
4. Follow the setup wizard to select your discovered blind

### Manual Configuration

1. Go to Settings → Devices & Services
2. Click "Add Integration"
3. Search for "Somfy Huna"
4. Select "Enter address manually"
5. Enter the MAC address of your blind (format: XX:XX:XX:XX:XX:XX)

## Usage

Once configured, your Somfy Huna blind will appear as a cover entity in Home Assistant with the following controls:

- **Open/Close**: Fully open or close the blind
- **Stop**: Stop any current movement
- **Position**: Set a specific position (0-100%)
- **Status**: View current position and movement state

## Configuration

The integration uses the following Bluetooth characteristics:

- **System ID**: `00002a23-0000-1000-8000-00805f9b34fb`
- **Challenge**: `4ad9759f-6df4-40f7-b0ec-7c007cb8995c`
- **Challenge Response**: `f322fa7d-f61e-4934-9e56-c2a50c3bf863`
- **Position Control**: `53667942-6c69-6e64-506f-736974696f6e`
- **Movement Info**: `76700571-0000-1000-8000-00805f9b34fb`
- **Adjust Commands**: `db323fd3-87a6-48cc-bc6b-7400251cc271`

## Battery Optimization

To preserve the blind's battery life, the integration:

- Disconnects automatically after 5 seconds of inactivity
- Uses infrequent polling (30 minutes) for status updates
- Only connects when commands are sent or status is requested
- Subscribes to notifications for real-time position updates during movement

## Troubleshooting

### Connection Issues

- Ensure the blind is within Bluetooth range
- Check that the blind is not connected to another device
- Verify the MAC address is correct
- Restart Home Assistant if connection problems persist

### Authentication Failures

- The integration uses AES encryption for authentication
- Ensure the `pycryptodome` dependency is installed
- Check Home Assistant logs for detailed error messages

### Position Reporting

- Position updates are received via Bluetooth notifications
- If position seems incorrect, try moving the blind manually to force a sync.
- Position scale: 0 = fully open, 100 = fully closed

## Development

To test the integration:

1. Install Home Assistant in development mode
2. Copy the integration files to `custom_components/somfy_huna/`
3. Update your blind's MAC address in the configuration
4. Restart Home Assistant and add the integration

## Contributing

Please report issues and submit pull requests to help improve this integration.

## License

This integration is released under the MIT License.
